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
_PNG_SIGNATURE: Final = b"\x89PNG\r\n\x1a\n"
_JPEG_SIGNATURE: Final = b"\xff\xd8\xff"


def _is_supported_image(head: bytes) -> bool:
    """JPEG, PNG or WebP by content (RIFF container with a WEBP tag), never by file name or header."""
    is_webp = head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    return head.startswith((_JPEG_SIGNATURE, _PNG_SIGNATURE)) or is_webp


def upload_image(file: FileStorage, *, owner_id: int | None = None) -> str:
    """Validate one uploaded image and return its URL (stub: nothing is stored, see the module docstring)."""
    data = file.stream.read(MAX_IMAGE_BYTES + 1)
    if not data:
        raise ValidationFailed("The image file is empty.", details={"image": ["The file is empty."]})
    if len(data) > MAX_IMAGE_BYTES:
        raise PayloadTooLarge("The image is larger than 5 MB.")
    if not _is_supported_image(data[:12]):
        raise UnsupportedMediaType("Only JPEG, PNG and WebP images are allowed.")
    logger.info("uploads stub: image accepted, nothing stored (owner given: %s)", owner_id is not None)
    return STUB_IMAGE_URL


def delete_image(url: str) -> None:
    """Delete the image behind ``url``; idempotent, ignores unknown and foreign URLs."""
    logger.info("uploads stub: delete_image ignored")
