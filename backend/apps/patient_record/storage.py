"""Private local storage helper for PatientDocument (never exposes raw storage paths)."""
import os
import uuid
from pathlib import Path

from django.conf import settings
from rest_framework.exceptions import NotFound, ValidationError

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


def get_private_storage_root() -> Path:
    default_root = Path(settings.REPO_ROOT) / "private_storage"
    root = Path(getattr(settings, "PRIVATE_STORAGE_ROOT", default_root)).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _resolve_safe_path(storage_key: str) -> Path:
    root = get_private_storage_root()
    target = (root / storage_key).resolve()
    if root not in target.parents:
        raise ValidationError({"storage": "Invalid storage key."})
    return target


def save_private_document(*, patient_id: uuid.UUID, uploaded_file) -> tuple[str, str, str, int]:
    if uploaded_file is None:
        raise ValidationError({"file": "A file upload is required."})
    if uploaded_file.size > MAX_UPLOAD_BYTES:
        raise ValidationError({"file": "File exceeds maximum allowed size of 10 MB."})

    safe_name = os.path.basename(getattr(uploaded_file, "name", "document.bin")) or "document.bin"
    content_type = getattr(uploaded_file, "content_type", "") or "application/octet-stream"
    storage_key = f"patients/{patient_id}/{uuid.uuid4().hex}"
    target = _resolve_safe_path(storage_key)
    target.parent.mkdir(parents=True, exist_ok=True)

    with target.open("wb") as dest:
        for chunk in uploaded_file.chunks():
            dest.write(chunk)

    return storage_key, safe_name, content_type, int(uploaded_file.size)


def open_private_document(storage_key: str):
    target = _resolve_safe_path(storage_key)
    if not target.exists():
        raise NotFound("Stored document file is missing.")
    return target.open("rb")
