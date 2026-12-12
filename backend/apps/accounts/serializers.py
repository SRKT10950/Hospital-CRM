"""Serializers for authentication, user management, roles, and current user profile."""
from decimal import Decimal

from rest_framework import serializers

from apps.accounts.models import Role, User


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(required=True, allow_blank=False, trim_whitespace=True)
    password = serializers.CharField(required=True, allow_blank=False, write_only=True)


class UserProfileSerializer(serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "full_name",
            "is_superuser",
            "roles",
            "permissions",
        ]
        read_only_fields = fields

    def get_roles(self, obj: User) -> list[str]:
        return obj.get_role_codes()

    def get_permissions(self, obj: User) -> list[str]:
        return obj.get_permission_codes()


class RoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ["id", "code", "name", "description", "is_active"]


class DoctorProfileInputSerializer(serializers.Serializer):
    department = serializers.UUIDField(required=False, allow_null=True)
    staff_code = serializers.CharField(max_length=40, required=False, allow_blank=True)
    full_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    specialization = serializers.CharField(max_length=120, required=False, allow_blank=True)
    consultation_fee = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, default=Decimal("0.00"))


class UserAdminSerializer(serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()
    role_ids = serializers.SerializerMethodField()
    doctor_profile = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "full_name",
            "is_active",
            "is_superuser",
            "roles",
            "role_ids",
            "doctor_profile",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_roles(self, obj: User) -> list[str]:
        return obj.get_role_codes()

    def get_role_ids(self, obj: User) -> list[str]:
        return [
            str(rid)
            for rid in obj.user_roles.filter(is_active=True, role__is_active=True).values_list("role_id", flat=True)
        ]

    def get_doctor_profile(self, obj: User):
        doc = getattr(obj, "doctor_profile", None)
        if doc is None:
            return None
        return {
            "id": str(doc.id),
            "staff_code": doc.staff_code,
            "full_name": doc.full_name,
            "department": str(doc.department_id),
            "department_name": doc.department.name,
            "specialization": doc.specialization,
            "consultation_fee": f"{doc.consultation_fee:.2f}",
            "is_active": doc.is_active,
        }


class UserCreateSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True)
    full_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    email = serializers.EmailField(required=False, allow_null=True, allow_blank=True, default=None)
    role_ids = serializers.ListField(child=serializers.UUIDField(), required=False, default=list)
    doctor_profile = DoctorProfileInputSerializer(required=False)


class UserUpdateSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_null=True, allow_blank=True)
    password = serializers.CharField(write_only=True, required=False, allow_blank=False)
    role_ids = serializers.ListField(child=serializers.UUIDField(), required=False)
    doctor_profile = DoctorProfileInputSerializer(required=False)
