"""Image upload services (docs/contracts/module-interfaces.md, C1; decision O3).

Other modules call ``upload_image`` and ``delete_image`` only; the bytes live behind ``ImageStorage``
(``app.uploads.storage``). The type is read from the file signature, never from the file name or the upload header.
"""

import logging
import re
from typing import Final

from werkzeug.datastructures import FileStorage

from app.auth.decorators import get_current_user
from app.common.errors import PayloadTooLarge, UnsupportedMediaType, ValidationFailed
from app.uploads.models import MAX_IMAGE_BYTES
from app.uploads.storage import DatabaseImageStorage, ImageStorage, StoredImage

logger = logging.getLogger(__name__)

IMAGE_URL_PREFIX: Final = "/api/images/"
MAX_IMAGE_MB: Final = MAX_IMAGE_BYTES // (1024 * 1024)
_IMAGE_URL: Final = re.compile(
    rf"{re.escape(IMAGE_URL_PREFIX)}([1-9][0-9]{{0,9}})"
)  # canonical: no sign, no leading zero
_SIGNATURES: Final = (
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
)
_DEFAULT_STORAGE: Final = DatabaseImageStorage()


def detect_content_type(head: bytes) -> str | None:
    """Content type by the file signature (JPEG, PNG, WebP), never by file name or upload header; ``None`` if unsupported."""
    for signature, content_type in _SIGNATURES:
        if head.startswith(signature):
            return content_type
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":  # RIFF container; WAVE and AVI are RIFF too
        return "image/webp"
    return None


def image_url(image_id: int) -> str:
    return f"{IMAGE_URL_PREFIX}{image_id}"


def upload_image(file: FileStorage, *, owner_id: int | None = None, storage: ImageStorage | None = None) -> str:
    """Validate and store one image and return its URL (``/api/images/{id}``).

    ``owner_id`` defaults to the logged-in user, so outside a request it must be given. It must be committed already.

    Raises:
        ValidationFailed: the file is empty (422).
        PayloadTooLarge: over 5 MB (413).
        UnsupportedMediaType: the bytes are not JPEG, PNG or WebP (415).
        app.uploads.storage.OwnerNotFoundError: ``owner_id`` is not a committed user (a bug of the caller).
    """
    if file.stream.seekable():
        file.stream.seek(0)  # the caller may have read the file already
    data = file.stream.read(MAX_IMAGE_BYTES + 1)
    if not data:
        raise ValidationFailed("The image file is empty.", details={"image": ["The file is empty."]})
    if len(data) > MAX_IMAGE_BYTES:
        raise PayloadTooLarge(f"The image is larger than {MAX_IMAGE_MB} MB.")
    content_type = detect_content_type(data[:12])
    if content_type is None:
        raise UnsupportedMediaType("Only JPEG, PNG and WebP images are allowed.")
    owner = get_current_user().id if owner_id is None else owner_id
    image_id = (storage or _DEFAULT_STORAGE).save(owner, content_type, data)
    logger.info("Image stored: id=%s type=%s bytes=%s", image_id, content_type, len(data))
    return image_url(image_id)


def delete_image(url: str, *, storage: ImageStorage | None = None) -> None:
    """Delete the image behind ``url``; idempotent, ignores unknown ids, empty strings and URLs that are not ours.

    Pass only a URL your own table stored, never one a client sent: there is no ownership check here.
    """
    match = _IMAGE_URL.fullmatch(url) if isinstance(url, str) else None
    if match is None:
        return
    (storage or _DEFAULT_STORAGE).delete(int(match.group(1)))


def get_image_content_type(image_id: int, *, storage: ImageStorage | None = None) -> str | None:
    """Content type of a stored image without reading its bytes, or ``None``."""
    return (storage or _DEFAULT_STORAGE).content_type_of(image_id)


def get_image(image_id: int, *, storage: ImageStorage | None = None) -> StoredImage | None:
    """The stored image for the read route, or ``None``."""
    return (storage or _DEFAULT_STORAGE).load(image_id)
