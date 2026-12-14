"""Hospital branding cache, upload validation, and private asset storage."""
import logging
import os
import uuid
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from rest_framework.exceptions import NotFound, ValidationError

from apps.settings_catalog.models import HospitalProfile

logger = logging.getLogger(__name__)

BRANDING_CACHE_KEY = "hospital_branding_active_v1"
BRANDING_CACHE_TTL = 300
MAX_BRANDING_BYTES = 2 * 1024 * 1024  # 2 MB
ALLOWED_IMAGE_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/webp": ".webp",
    "image/svg+xml": ".svg",
    "image/x-icon": ".ico",
    "image/vnd.microsoft.icon": ".ico",
}
ASSET_FIELD_MAP = {
    "logo": "logo_storage_key",
    "favicon": "favicon_storage_key",
    "login_background": "login_bg_storage_key",
}


def _branding_storage_root() -> Path:
    default_root = Path(settings.REPO_ROOT) / "private_storage"
    root = Path(getattr(settings, "PRIVATE_STORAGE_ROOT", default_root)).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _resolve_branding_path(storage_key: str) -> Path:
    root = _branding_storage_root()
    target = (root / storage_key).resolve()
    if root not in target.parents:
        raise ValidationError({"asset": "Invalid branding asset path."})
    return target


def invalidate_branding_cache() -> None:
    try:
        cache.delete(BRANDING_CACHE_KEY)
    except Exception:
        logger.exception("Failed to invalidate hospital branding cache.")


def get_cached_branding() -> dict:
    try:
        cached = cache.get(BRANDING_CACHE_KEY)
    except Exception:
        logger.exception("Failed to read hospital branding cache.")
        cached = None
    if cached is not None:
        return cached

    hospital = HospitalProfile.objects.filter(is_active=True).order_by("created_at").first()
    if hospital is None:
        display_name = os.environ.get("HOSPITAL_DISPLAY_NAME", "Healthcare CRM")
        data = {
            "legal_name": os.environ.get("HOSPITAL_LEGAL_NAME", display_name),
            "display_name": display_name,
            "short_name": os.environ.get("HOSPITAL_SHORT_NAME", display_name),
            "browser_title": os.environ.get("HOSPITAL_BROWSER_TITLE", display_name),
            "primary_color": "#1f6688",
            "secondary_color": "#174b68",
            "accent_color": "#167d78",
            "timezone": os.environ.get("TIME_ZONE", "Asia/Kolkata"),
            "currency": os.environ.get("HOSPITAL_CURRENCY", "INR"),
            "gstin": os.environ.get("HOSPITAL_GSTIN", ""),
            "registration_number": os.environ.get("HOSPITAL_REGISTRATION_NUMBER", ""),
            "address": os.environ.get("HOSPITAL_ADDRESS", ""),
            "phone": os.environ.get("HOSPITAL_PHONE", ""),
            "email": os.environ.get("HOSPITAL_EMAIL", ""),
            "pdf_header_text": "",
            "pdf_footer_text": "",
            "logo_url": "",
            "favicon_url": "",
            "login_background_url": "",
        }
    else:
        data = {
            "hospital_id": str(hospital.id),
            "legal_name": hospital.legal_name,
            "display_name": hospital.display_name,
            "short_name": hospital.short_name or hospital.display_name,
            "browser_title": hospital.browser_title or hospital.display_name,
            "primary_color": hospital.primary_color or "#1f6688",
            "secondary_color": hospital.secondary_color or "#174b68",
            "accent_color": hospital.accent_color or "#167d78",
            "timezone": hospital.timezone or "Asia/Kolkata",
            "currency": hospital.currency or "INR",
            "gstin": hospital.gstin,
            "registration_number": hospital.registration_number,
            "address": hospital.address,
            "phone": hospital.phone,
            "email": hospital.email,
            "pdf_header_text": hospital.pdf_header_text,
            "pdf_footer_text": hospital.pdf_footer_text,
            "logo_url": "/api/v1/settings/branding/assets/logo/" if hospital.logo_storage_key else "",
            "favicon_url": "/api/v1/settings/branding/assets/favicon/" if hospital.favicon_storage_key else "",
            "login_background_url": (
                "/api/v1/settings/branding/assets/login_background/" if hospital.login_bg_storage_key else ""
            ),
        }

    try:
        cache.set(BRANDING_CACHE_KEY, data, BRANDING_CACHE_TTL)
    except Exception:
        logger.exception("Failed to write hospital branding cache.")
    return data


def save_branding_asset(*, hospital: HospitalProfile, asset_type: str, uploaded_file) -> str:
    if asset_type not in ASSET_FIELD_MAP:
        raise ValidationError({"asset_type": "Invalid asset type. Must be logo, favicon, or login_background."})
    if uploaded_file is None:
        raise ValidationError({"file": "An image file is required."})
    if uploaded_file.size > MAX_BRANDING_BYTES:
        raise ValidationError({"file": "Branding image exceeds maximum size of 2 MB."})

    content_type = (getattr(uploaded_file, "content_type", "") or "").lower().split(";")[0].strip()
    if content_type not in ALLOWED_IMAGE_TYPES:
        raise ValidationError({"file": f"Unsupported image type '{content_type}'. Allowed: PNG, JPG, WEBP, SVG, ICO."})

    ext = ALLOWED_IMAGE_TYPES[content_type]
    storage_key = f"branding/{hospital.id}/{asset_type}_{uuid.uuid4().hex}{ext}"
    target = _resolve_branding_path(storage_key)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("wb") as dest:
        for chunk in uploaded_file.chunks():
            dest.write(chunk)

    field_name = ASSET_FIELD_MAP[asset_type]
    setattr(hospital, field_name, storage_key)
    hospital.version += 1
    hospital.save(update_fields=[field_name, "version", "updated_at"])
    invalidate_branding_cache()
    return f"/api/v1/settings/branding/assets/{asset_type}/"


def open_branding_asset(asset_type: str):
    if asset_type not in ASSET_FIELD_MAP:
        raise NotFound("Unknown branding asset type.")
    hospital = HospitalProfile.objects.filter(is_active=True).order_by("created_at").first()
    if hospital is None:
        raise NotFound("No active hospital profile configured.")
    storage_key = getattr(hospital, ASSET_FIELD_MAP[asset_type], "")
    if not storage_key:
        raise NotFound("Branding asset not configured.")
    target = _resolve_branding_path(storage_key)
    if not target.exists():
        raise NotFound("Branding asset file missing.")
    ext = target.suffix.lower()
    mime = next((k for k, v in ALLOWED_IMAGE_TYPES.items() if v == ext), "application/octet-stream")
    return target.open("rb"), mime, target.name
