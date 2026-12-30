"""Safe file upload validation (magic bytes, MIME, size limits, and randomized storage names)."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from app.core.config import settings
from app.core.exceptions import HaloException

ALLOWED_IMAGE_SIGNATURES: dict[str, tuple[str, ...]] = {
    "image/jpeg": (".jpg", ".jpeg"),
    "image/png": (".png",),
    "image/webp": (".webp",),
    "image/gif": (".gif",),
}

ALLOWED_REPORT_MIMES: dict[str, tuple[str, ...]] = {
    "application/pdf": (".pdf",),
    **ALLOWED_IMAGE_SIGNATURES,
}

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._\- ]+")


def sanitize_filename(filename: str | None, fallback: str = "upload") -> str:
    if not filename:
        return fallback
    base = Path(filename).name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip(" ._")
    return (cleaned or fallback)[:200]


def detect_mime_from_bytes(data: bytes) -> str | None:
    """Detect actual file type using magic bytes rather than trusting client headers."""
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


async def read_and_validate_upload(
    upload: UploadFile,
    *,
    allowed_mimes: dict[str, tuple[str, ...]],
    max_bytes: int,
) -> tuple[bytes, str, str, str]:
    """Read, validate, and hash an uploaded file.

    Returns (content_bytes, detected_mime, sanitized_original_name, sha256_hex).
    """
    content = await upload.read(max_bytes + 1)
    if not content:
        raise HaloException("Uploaded file is empty.", status_code=400, error_code="EMPTY_FILE")
    if len(content) > max_bytes:
        raise HaloException(
            f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.",
            status_code=413,
            error_code="FILE_TOO_LARGE",
        )

    detected_mime = detect_mime_from_bytes(content)
    if not detected_mime or detected_mime not in allowed_mimes:
        allowed_list = ", ".join(sorted(allowed_mimes.keys()))
        raise HaloException(
            f"Unsupported or invalid file format. Allowed types: {allowed_list}.",
            status_code=415,
            error_code="UNSUPPORTED_MEDIA_TYPE",
        )

    original_name = sanitize_filename(upload.filename)
    checksum = hashlib.sha256(content).hexdigest()
    return content, detected_mime, original_name, checksum


def save_upload_bytes(content: bytes, detected_mime: str, subdir: str) -> str:
    """Persist validated file bytes under a randomized filename outside web root."""
    ext_map = {
        "application/pdf": ".pdf",
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "image/gif": ".gif",
    }
    ext = ext_map.get(detected_mime, ".bin")
    folder = settings.upload_path / subdir
    folder.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid4().hex}{ext}"
    target = (folder / stored_name).resolve()
    if folder.resolve() not in target.parents:
        raise HaloException("Invalid storage path.", status_code=400, error_code="INVALID_PATH")
    target.write_bytes(content)
    return f"{subdir}/{stored_name}"


def delete_upload_file(relative_path: str) -> None:
    """Best-effort safe deletion of a previously stored upload."""
    try:
        base = settings.upload_path.resolve()
        target = (base / relative_path).resolve()
        if base in target.parents and target.is_file():
            target.unlink()
    except OSError:
        pass
