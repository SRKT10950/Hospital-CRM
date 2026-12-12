"""Free revisit eligibility and inclusive timezone boundary calculation."""
import calendar
from datetime import date, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.utils import timezone

from apps.opd.models import OPDEncounter
from apps.patients.models import Patient
from apps.reception.models import Visit
from apps.settings_catalog.models import DoctorProfile, HospitalProfile


def add_calendar_months(start_date: date, months: int) -> date:
    total_months = (start_date.month - 1) + months
    year = start_date.year + total_months // 12
    month = (total_months % 12) + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(start_date.day, last_day))


def compute_revisit_expiry(anchor_date: date, duration: int, unit: str) -> date:
    if unit == "weeks":
        return anchor_date + timedelta(weeks=duration)
    if unit == "months":
        return add_calendar_months(anchor_date, duration)
    return anchor_date + timedelta(days=duration)


def _get_hospital_tz(visit: Visit | None = None) -> ZoneInfo:
    tz_name = None
    if visit is not None and visit.department_id:
        tz_name = getattr(visit.department.hospital, "timezone", None)
    if not tz_name:
        hosp = HospitalProfile.objects.filter(is_active=True).order_by("created_at").first()
        tz_name = hosp.timezone if hosp else "Asia/Kolkata"
    try:
        return ZoneInfo(tz_name or "Asia/Kolkata")
    except Exception:
        return ZoneInfo("Asia/Kolkata")


def evaluate_free_revisit(
    *,
    patient: Patient,
    doctor: DoctorProfile | None,
    visit: Visit,
) -> dict:
    """Determine consultation fee and free-revisit eligibility (same patient & doctor, inclusive local date)."""
    if doctor is None:
        return {
            "original_consultation_fee": Decimal("0.00"),
            "revisit_waiver_amount": Decimal("0.00"),
            "effective_consultation_fee": Decimal("0.00"),
            "is_free_revisit": False,
            "revisit_policy_version": 1,
            "anchor_encounter": None,
        }

    base_fee = doctor.consultation_fee or Decimal("0.00")
    policy_ver = doctor.revisit_policy_version or 1

    if doctor.revisit_duration <= 0 or base_fee <= Decimal("0.00"):
        return {
            "original_consultation_fee": base_fee,
            "revisit_waiver_amount": Decimal("0.00"),
            "effective_consultation_fee": base_fee,
            "is_free_revisit": False,
            "revisit_policy_version": policy_ver,
            "anchor_encounter": None,
        }

    tz = _get_hospital_tz(visit)
    current_dt = visit.check_in_at or timezone.now()
    current_local_date = current_dt.astimezone(tz).date()

    if doctor.revisit_effective_date and current_local_date < doctor.revisit_effective_date:
        return {
            "original_consultation_fee": base_fee,
            "revisit_waiver_amount": Decimal("0.00"),
            "effective_consultation_fee": base_fee,
            "is_free_revisit": False,
            "revisit_policy_version": policy_ver,
            "anchor_encounter": None,
        }

    # Anchor to most recent qualifying completed PAID consultation for the same patient & doctor
    anchor = (
        OPDEncounter.objects.select_related("visit")
        .filter(
            patient=patient,
            doctor=doctor,
            status="finalized",
            is_free_revisit=False,
            effective_consultation_fee__gt=Decimal("0.00"),
        )
        .exclude(visit__status__in=("cancelled", "no_show"))
        .order_by("-finalized_at", "-created_at")
        .first()
    )
    if anchor is None:
        return {
            "original_consultation_fee": base_fee,
            "revisit_waiver_amount": Decimal("0.00"),
            "effective_consultation_fee": base_fee,
            "is_free_revisit": False,
            "revisit_policy_version": policy_ver,
            "anchor_encounter": None,
        }

    anchor_dt = anchor.finalized_at or anchor.visit.check_in_at or anchor.created_at
    anchor_local_date = anchor_dt.astimezone(tz).date()
    expiry_date = compute_revisit_expiry(anchor_local_date, doctor.revisit_duration, doctor.revisit_unit)

    if anchor_local_date <= current_local_date <= expiry_date:
        return {
            "original_consultation_fee": base_fee,
            "revisit_waiver_amount": base_fee,
            "effective_consultation_fee": Decimal("0.00"),
            "is_free_revisit": True,
            "revisit_policy_version": policy_ver,
            "anchor_encounter": anchor,
        }

    return {
        "original_consultation_fee": base_fee,
        "revisit_waiver_amount": Decimal("0.00"),
        "effective_consultation_fee": base_fee,
        "is_free_revisit": False,
        "revisit_policy_version": policy_ver,
        "anchor_encounter": None,
    }
