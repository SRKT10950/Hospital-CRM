"""Abuse throttles for unauthenticated appointment booking."""
import hashlib

from rest_framework.throttling import AnonRateThrottle


class PublicBookingIPThrottle(AnonRateThrottle):
    scope = "public_booking_ip"
    rate = "12/hour"


class PublicBookingPatientThrottle(AnonRateThrottle):
    """Limit password guesses and booking attempts per patient ID, even across IPs."""

    scope = "public_booking_patient"
    rate = "5/hour"

    def get_cache_key(self, request, view):
        data = request.data
        if not hasattr(data, "get"):
            return None
        patient_id = str(data.get("patient_id", "")).strip().casefold()
        if not patient_id:
            return None
        ident = hashlib.sha256(patient_id.encode("utf-8")).hexdigest()
        return self.cache_format % {"scope": self.scope, "ident": ident}


class PublicBookingContactThrottle(AnonRateThrottle):
    """Limit public new-patient requests by normalized contact number."""

    scope = "public_booking_contact"
    rate = "3/day"

    def get_cache_key(self, request, view):
        data = request.data
        if not hasattr(data, "get"):
            return None
        phone = "".join(char for char in str(data.get("phone", "")) if char.isdigit())
        if len(phone) < 8:
            return None
        ident = hashlib.sha256(phone.encode("utf-8")).hexdigest()
        return self.cache_format % {"scope": self.scope, "ident": ident}
