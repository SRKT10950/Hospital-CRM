"""Public patient appointment booking, protected by patient credentials and abuse throttles."""
import hashlib
import uuid
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.core import signing
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.patients.models import Patient
from apps.reception.models import Appointment, PublicAppointmentRequest
from apps.reception.services import create_appointment
from apps.reception.throttling import PublicBookingContactThrottle, PublicBookingIPThrottle, PublicBookingPatientThrottle
from apps.settings_catalog.models import Department, DoctorProfile

_challenge_signer = signing.TimestampSigner(salt="public-opd-booking")
_DUMMY_PASSWORD_HASH = make_password("not-a-real-patient-password")
_GENERIC_AUTH_ERROR = "Patient ID or portal password could not be verified. Contact reception if you need portal access."


def _verify_challenge(token: str) -> None:
    try:
        _challenge_signer.unsign(token, max_age=3600)
    except signing.BadSignature as exc:
        raise serializers.ValidationError({"challenge": "Refresh the booking form and try again."}) from exc
    try:
        _, ts_b62, _ = token.rsplit(":", 2)
        issued_epoch = signing.b62_decode(ts_b62)
    except (ValueError, TypeError) as exc:
        raise serializers.ValidationError({"challenge": "Refresh the booking form and try again."}) from exc
    if timezone.now().timestamp() - issued_epoch < 2:
        raise serializers.ValidationError({"challenge": "Please take a moment to review the form before submitting."})
    token_digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    if not cache.add(f"public_booking_challenge:{token_digest}", "used", timeout=3600):
        raise serializers.ValidationError({"challenge": "Refresh the booking form and try again."})


class PublicBookingReadThrottle(AnonRateThrottle):
    scope = "public_booking_read"
    rate = "60/hour"


class PublicBookingOptionsView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [PublicBookingReadThrottle]

    def get(self, request):
        departments = Department.objects.filter(is_active=True).order_by("name").values("id", "name")
        doctors = (
            DoctorProfile.objects.filter(is_active=True, department__is_active=True)
            .select_related("department")
            .order_by("full_name")
            .values("id", "full_name", "specialization", "department_id")
        )
        return Response({"departments": list(departments), "doctors": list(doctors)})


class PublicBookingChallengeView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [PublicBookingIPThrottle]

    def get(self, request):
        return Response({"challenge": _challenge_signer.sign(str(uuid.uuid4()))})


class PublicAppointmentSerializer(serializers.Serializer):
    patient_id = serializers.CharField(max_length=64, trim_whitespace=True)
    password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)
    department = serializers.PrimaryKeyRelatedField(queryset=Department.objects.filter(is_active=True))
    doctor = serializers.PrimaryKeyRelatedField(
        queryset=DoctorProfile.objects.filter(is_active=True, department__is_active=True),
        required=False,
        allow_null=True,
    )
    scheduled_at = serializers.DateTimeField()
    challenge = serializers.CharField(max_length=200, write_only=True)
    website = serializers.CharField(max_length=200, required=False, allow_blank=True, write_only=True)

    def validate_patient_id(self, value):
        normalized = (value or "").strip()
        if not normalized:
            raise serializers.ValidationError("Enter a valid Patient ID (MRN).")
        return normalized

    def validate_scheduled_at(self, value):
        now = timezone.now()
        if value < now + timedelta(minutes=5):
            raise serializers.ValidationError("Choose a time at least 5 minutes from now.")
        if value > now + timedelta(days=90):
            raise serializers.ValidationError("Appointments can be booked up to 90 days ahead.")
        return value

    def validate(self, attrs):
        doctor = attrs.get("doctor")
        if doctor and doctor.department_id != attrs["department"].id:
            raise serializers.ValidationError({"doctor": "Choose a clinician from the selected department."})

        _verify_challenge(attrs["challenge"])
        return attrs


class PublicAppointmentCreateView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [PublicBookingIPThrottle, PublicBookingPatientThrottle]

    @transaction.atomic
    def post(self, request):
        serializer = PublicAppointmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        # Silently absorb submissions that fill the off-screen honeypot.
        if data.get("website"):
            return Response({"detail": _GENERIC_AUTH_ERROR}, status=status.HTTP_400_BAD_REQUEST)

        patient = Patient.objects.select_for_update().filter(
            mrn__iexact=data["patient_id"], is_active=True, merged_into__isnull=True
        ).first()
        password_hash = patient.password_hash if patient and patient.password_hash else _DUMMY_PASSWORD_HASH
        password_valid = check_password(data["password"], password_hash)
        if patient is None or not patient.password_hash or not password_valid:
            return Response({"detail": _GENERIC_AUTH_ERROR}, status=status.HTTP_400_BAD_REQUEST)

        same_day = Appointment.objects.filter(
            patient=patient,
            department=data["department"],
            scheduled_at__date=timezone.localdate(data["scheduled_at"]),
            status__in=("scheduled", "checked_in"),
        ).exists()
        if same_day:
            return Response(
                {"detail": "An active appointment already exists for this department on that date."},
                status=status.HTTP_409_CONFLICT,
            )

        appointment = create_appointment(
            validated_data={
                "patient": patient,
                "department": data["department"],
                "doctor": data.get("doctor"),
                "scheduled_at": data["scheduled_at"],
                "source": "online",
                "notes": "",
            },
            actor=None,
            request=request,
        )
        return Response(
            {
                "message": "Your appointment has been booked. Contact reception if you need to change it.",
                "appointment_id": str(appointment.id),
            },
            status=status.HTTP_201_CREATED,
        )


class PublicAppointmentRequestSerializer(serializers.Serializer):
    legal_name = serializers.CharField(max_length=200, trim_whitespace=True)
    phone = serializers.CharField(max_length=32, trim_whitespace=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    department = serializers.PrimaryKeyRelatedField(queryset=Department.objects.filter(is_active=True))
    doctor = serializers.PrimaryKeyRelatedField(
        queryset=DoctorProfile.objects.filter(is_active=True, department__is_active=True),
        required=False, allow_null=True,
    )
    scheduled_at = serializers.DateTimeField()
    challenge = serializers.CharField(max_length=200, write_only=True)
    website = serializers.CharField(max_length=200, required=False, allow_blank=True, write_only=True)

    def validate_phone(self, value):
        normalized = "".join(char for char in value if char.isdigit())
        if len(normalized) < 8 or len(normalized) > 15:
            raise serializers.ValidationError("Enter a valid phone number.")
        return value.strip()

    def validate_scheduled_at(self, value):
        now = timezone.now()
        if value < now + timedelta(minutes=5):
            raise serializers.ValidationError("Choose a time at least 5 minutes from now.")
        if value > now + timedelta(days=90):
            raise serializers.ValidationError("Appointments can be requested up to 90 days ahead.")
        return value

    def validate(self, attrs):
        doctor = attrs.get("doctor")
        if doctor and doctor.department_id != attrs["department"].id:
            raise serializers.ValidationError({"doctor": "Choose a clinician from the selected department."})
        _verify_challenge(attrs["challenge"])
        return attrs


class PublicAppointmentRequestCreateView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [PublicBookingIPThrottle, PublicBookingContactThrottle]

    def post(self, request):
        serializer = PublicAppointmentRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if data.get("website"):
            return Response({"message": "Your request has been received."}, status=status.HTTP_202_ACCEPTED)
        pending = PublicAppointmentRequest.objects.filter(status="pending", phone=data["phone"]).exists()
        if not pending:
            PublicAppointmentRequest.objects.create(
                legal_name=data["legal_name"], phone=data["phone"], email=data.get("email", ""),
                department=data["department"], doctor=data.get("doctor"), scheduled_at=data["scheduled_at"],
            )
        return Response(
            {"message": "Your request has been received. Reception will contact you to verify details. No patient profile or appointment has been created yet."},
            status=status.HTTP_202_ACCEPTED,
        )
