"""Image read route (docs/contracts/api/users.md, "Images"). Owner: C1 Musli.

There is no upload endpoint: other modules receive the file in their own endpoint and call ``upload_image``.
"""

from typing import Final

from flask import Blueprint, Response

from app.common.errors import NotFound
from app.uploads import services
from app.uploads.storage import MAX_IMAGE_ID

bp = Blueprint("uploads", __name__, url_prefix="/api")

_IMAGE_HEADERS: Final = {
    "Cache-Control": "public, max-age=31536000, immutable",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'",
}


@bp.get(f"/images/<int(min=1, max={MAX_IMAGE_ID}):image_id>")
def get_image(image_id: int) -> Response:
    """The image bytes. No token: the URL is used in ``<img src>``, which cannot send one."""
    image = services.get_image(image_id)
    if image is None:
        raise NotFound("Image not found.")
    return Response(image.data, mimetype=image.content_type, headers=_IMAGE_HEADERS)
