"""Image upload services (docs/contracts/module-interfaces.md, C1; decision O3).

STUB (T-0.7): ``upload_image`` applies the real size and type rules but stores nothing; ``delete_image`` does nothing.
The real storage (database behind an ``ImageStorage`` interface) arrives in T-1.4.
"""

import logging
from typing import Final

from werkzeug.datastructures import FileStorage

from app.common.errors import PayloadTooLarge, UnsupportedMediaType, ValidationFailed
from app.uploads.models import MAX_IMAGE_BYTES

logger = logging.getLogger(__name__)

IMAGE_URL_PREFIX: Final = "/api/images/"
STUB_IMAGE_URL: Final = f"{IMAGE_URL_PREFIX}0"
MAX_IMAGE_MB: Final = MAX_IMAGE_BYTES // (1024 * 1024)
_SIGNATURES: Final = (
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
)


def detect_content_type(head: bytes) -> str | None:
    """Content type by the file signature (JPEG, PNG, WebP), never by file name or upload header; ``None`` if unsupported."""
    for signature, content_type in _SIGNATURES:
        if head.startswith(signature):
            return content_type
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":  # RIFF container; WAVE and AVI are RIFF too
        return "image/webp"
    return None


def upload_image(file: FileStorage, *, owner_id: int | None = None) -> str:
    """Validate one uploaded image and return its URL (stub: nothing is stored, see the module docstring)."""
    data = file.stream.read(MAX_IMAGE_BYTES + 1)
    if not data:
        raise ValidationFailed("The image file is empty.", details={"image": ["The file is empty."]})
    if len(data) > MAX_IMAGE_BYTES:
        raise PayloadTooLarge(f"The image is larger than {MAX_IMAGE_MB} MB.")
    if detect_content_type(data[:12]) is None:
        raise UnsupportedMediaType("Only JPEG, PNG and WebP images are allowed.")
    logger.info("uploads stub: image accepted, nothing stored (owner given: %s)", owner_id is not None)
    return STUB_IMAGE_URL


def delete_image(url: str) -> None:
    """Delete the image behind ``url``; idempotent, ignores unknown and foreign URLs."""
    logger.info("uploads stub: delete_image ignored")
