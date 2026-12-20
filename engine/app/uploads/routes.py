"""Image read route (docs/contracts/api/users.md, "Images"). Owner: C1 Musli.

There is no upload endpoint: other modules receive the file in their own endpoint and call ``upload_image``.
"""

from typing import Final

from flask import Blueprint, Response, request

from app.common.errors import NotFound
from app.uploads import services
from app.uploads.storage import MAX_IMAGE_ID

bp = Blueprint("uploads", __name__, url_prefix="/api")

_IMAGE_HEADERS: Final = {
    "Cache-Control": "public, max-age=31536000, immutable",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'",
}


def _etag(image_id: int) -> str:
    """Images are immutable (a new upload gets a new id), so the id alone identifies the bytes."""
    return f'"{image_id}"'


def _matches_etag(header: str, etag: str) -> bool:
    candidates = {part.strip().removeprefix("W/") for part in header.split(",")}
    return etag in candidates or "*" in candidates


@bp.get(f"/images/<int(min=1, max={MAX_IMAGE_ID}):image_id>")
def get_image(image_id: int) -> Response:
    """The image bytes. No token: the URL is used in ``<img src>``, which cannot send one."""
    etag = _etag(image_id)
    headers = {**_IMAGE_HEADERS, "ETag": etag}
    content_type = services.get_image_content_type(image_id)
    if content_type is None:
        raise NotFound("Image not found.")
    if _matches_etag(request.headers.get("If-None-Match", ""), etag):
        return Response(status=304, headers=headers)  # the bytes are not read from the database
    image = services.get_image(image_id)
    if image is None:  # deleted between the two reads
        raise NotFound("Image not found.")
    return Response(image.data, mimetype=image.content_type, headers=headers)
