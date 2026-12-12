"""Authentication and User Management service layer."""
import uuid
from decimal import Decimal

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import status
from rest_framework.exceptions import APIException, NotFound, ValidationError

from apps.accounts.models import Role, User, UserRole
from apps.core.audit import record_audit_event
from apps.core.exceptions import ConflictError
from apps.settings_catalog.models import Department, DoctorProfile


class InvalidCredentialsError(APIException):
    status_code = status.HTTP_401_UNAUTHORIZED
    default_detail = "Invalid username or password."
    default_code = "authentication_failed"


def authenticate_and_login(request, *, username: str, password: str) -> User:
    """Authenticate credentials, create session, and record an audit event."""
    user = authenticate(request=request, username=username, password=password)
    if user is None:
        record_audit_event(
            action="auth.login_failed",
            resource_type="user",
            resource_id="",
            request=request,
            changed_fields={"username": username},
        )
        raise InvalidCredentialsError()

    if not user.is_active:
        raise InvalidCredentialsError("User account is inactive.")

    login(request, user)
    record_audit_event(
        action="auth.login",
        resource_type="user",
        resource_id=str(user.id),
        actor=user,
        request=request,
    )
    return user


def logout_user(request) -> None:
    """Record logout audit event and clear the session."""
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        record_audit_event(
            action="auth.logout",
            resource_type="user",
            resource_id=str(user.id),
            actor=user,
            request=request,
        )
    logout(request)


def _validate_user_password(raw_password: str, user: User | None = None) -> None:
    try:
        validate_password(raw_password, user=user)
    except DjangoValidationError as exc:
        raise ValidationError({"password": list(exc.messages)}) from exc


def _resolve_department(department_id: uuid.UUID | None) -> Department:
    if department_id is not None:
        dept = Department.objects.filter(id=department_id, is_active=True).first()
        if dept is None:
            raise ValidationError({"doctor_profile": "Selected department not found or inactive."})
        return dept
    dept = Department.objects.filter(is_active=True).order_by("created_at").first()
    if dept is None:
        raise ValidationError({"doctor_profile": "No active department configured to link Doctor Master."})
    return dept


def _sync_doctor_profile(
    *,
    user: User,
    doctor_data: dict | None,
    has_doctor_role: bool,
    actor,
) -> DoctorProfile | None:
    data = doctor_data or {}
    locked_doc = DoctorProfile.objects.select_for_update().filter(user=user).first()

    if not has_doctor_role:
        if locked_doc is not None and locked_doc.is_active:
            locked_doc.is_active = False
            locked_doc.updated_by = actor
            locked_doc.version += 1
            locked_doc.save(update_fields=["is_active", "updated_by", "version", "updated_at"])
        return locked_doc

    resolved_name = (data.get("full_name") or user.full_name or user.username).strip()

    if locked_doc is not None:
        if "department" in data and data["department"] is not None:
            locked_doc.department = _resolve_department(data["department"])
        locked_doc.full_name = resolved_name
        if "specialization" in data:
            locked_doc.specialization = data["specialization"]
        if "consultation_fee" in data and data["consultation_fee"] is not None:
            locked_doc.consultation_fee = Decimal(str(data["consultation_fee"]))
        locked_doc.is_active = user.is_active
        locked_doc.updated_by = actor
        locked_doc.version += 1
        locked_doc.save()
        return locked_doc

    department = _resolve_department(data.get("department"))
    staff_code = (data.get("staff_code") or "").strip() or f"DOC-{str(user.id)[:8].upper()}"
    if DoctorProfile.objects.filter(staff_code=staff_code).exists():
        staff_code = f"DOC-{uuid.uuid4().hex[:8].upper()}"

    return DoctorProfile.objects.create(
        user=user,
        department=department,
        staff_code=staff_code,
        full_name=resolved_name,
        specialization=data.get("specialization", ""),
        consultation_fee=Decimal(str(data.get("consultation_fee", "0.00"))),
        is_active=True,
        created_by=actor,
        updated_by=actor,
    )


@transaction.atomic
def create_user_with_roles(
    *,
    username: str,
    password: str,
    full_name: str = "",
    email: str | None = None,
    role_ids: list[uuid.UUID] | None = None,
    doctor_profile_data: dict | None = None,
    actor,
    request=None,
) -> User:
    clean_username = (username or "").strip()
    if User.objects.filter(username=clean_username).exists():
        raise ValidationError({"username": "A user with this username already exists."})
    clean_email = (email or "").strip() or None
    if clean_email and User.objects.filter(email=clean_email).exists():
        raise ValidationError({"email": "A user with this email already exists."})

    user = User(
        username=clean_username,
        full_name=(full_name or "").strip(),
        email=clean_email,
        is_active=True,
    )
    _validate_user_password(password, user=user)
    user.set_password(password)
    user.save()

    roles = list(Role.objects.filter(id__in=role_ids or [], is_active=True))
    if role_ids and len(roles) != len(set(role_ids)):
        raise ValidationError({"role_ids": "One or more selected roles are invalid or inactive."})

    for role in roles:
        UserRole.objects.create(
            user=user,
            role=role,
            is_active=True,
            created_by=actor,
            updated_by=actor,
        )

    has_doctor_role = any(r.code.lower() == "doctor" for r in roles)
    if has_doctor_role:
        _sync_doctor_profile(user=user, doctor_data=doctor_profile_data, has_doctor_role=True, actor=actor)

    record_audit_event(
        action="accounts.user_created",
        resource_type="user",
        resource_id=str(user.id),
        actor=actor,
        request=request,
        changed_fields={"username": user.username, "roles": [r.code for r in roles]},
    )
    return user


@transaction.atomic
def update_user_with_roles(
    *,
    user_id: uuid.UUID,
    validated_data: dict,
    actor,
    request=None,
) -> User:
    user = User.objects.select_for_update().filter(id=user_id).first()
    if user is None:
        raise NotFound("User not found.")

    if "full_name" in validated_data:
        user.full_name = (validated_data["full_name"] or "").strip()
    if "email" in validated_data:
        clean_email = (validated_data["email"] or "").strip() or None
        if clean_email and User.objects.filter(email=clean_email).exclude(id=user.id).exists():
            raise ValidationError({"email": "Another user already uses this email."})
        user.email = clean_email
    if validated_data.get("password"):
        _validate_user_password(validated_data["password"], user=user)
        user.set_password(validated_data["password"])
    user.save()

    if "role_ids" in validated_data:
        target_role_ids = list(dict.fromkeys(validated_data["role_ids"]))
        roles = list(Role.objects.filter(id__in=target_role_ids, is_active=True))
        if len(roles) != len(target_role_ids):
            raise ValidationError({"role_ids": "One or more selected roles are invalid or inactive."})

        target_set = {r.id for r in roles}
        UserRole.objects.filter(user=user, is_active=True).exclude(role_id__in=target_set).update(
            is_active=False, updated_by=actor
        )
        for role in roles:
            ur, created = UserRole.objects.get_or_create(
                user=user,
                role=role,
                defaults={"is_active": True, "created_by": actor, "updated_by": actor},
            )
            if not created and not ur.is_active:
                ur.is_active = True
                ur.updated_by = actor
                ur.save(update_fields=["is_active", "updated_by", "updated_at"])

        has_doctor_role = any(r.code.lower() == "doctor" for r in roles)
        _sync_doctor_profile(
            user=user,
            doctor_data=validated_data.get("doctor_profile"),
            has_doctor_role=has_doctor_role,
            actor=actor,
        )
    elif "doctor_profile" in validated_data or "full_name" in validated_data:
        has_doctor_role = user.user_roles.filter(is_active=True, role__code__iexact="doctor", role__is_active=True).exists()
        if has_doctor_role:
            _sync_doctor_profile(
                user=user,
                doctor_data=validated_data.get("doctor_profile"),
                has_doctor_role=True,
                actor=actor,
            )

    record_audit_event(
        action="accounts.user_updated",
        resource_type="user",
        resource_id=str(user.id),
        actor=actor,
        request=request,
        changed_fields={"fields": [k for k in validated_data.keys() if k != "password"]},
    )
    return user


@transaction.atomic
def set_user_active_state(*, user_id: uuid.UUID, active: bool, actor, request=None) -> User:
    user = User.objects.select_for_update().filter(id=user_id).first()
    if user is None:
        raise NotFound("User not found.")
    if not active and actor is not None and user.id == actor.id:
        raise ValidationError({"user": "You cannot deactivate your own account."})
    if user.is_active == active:
        raise ConflictError(f"User is already {'active' if active else 'inactive'}.")

    user.is_active = active
    user.save(update_fields=["is_active", "updated_at"])

    changed_fields = {}
    locked_doc = DoctorProfile.objects.select_for_update().filter(user=user).first()
    if locked_doc is not None:
        has_doctor_role = user.user_roles.filter(
            is_active=True, role__code__iexact="doctor", role__is_active=True
        ).exists()
        target_doc_active = active and has_doctor_role
        if locked_doc.is_active != target_doc_active:
            locked_doc.is_active = target_doc_active
            locked_doc.updated_by = actor
            locked_doc.version += 1
            locked_doc.save(update_fields=["is_active", "updated_by", "version", "updated_at"])
            changed_fields["doctor_profile_id"] = str(locked_doc.id)
            changed_fields["doctor_is_active"] = target_doc_active

    record_audit_event(
        action="accounts.user_reactivated" if active else "accounts.user_deactivated",
        resource_type="user",
        resource_id=str(user.id),
        actor=actor,
        request=request,
        changed_fields=changed_fields,
    )
    return user
