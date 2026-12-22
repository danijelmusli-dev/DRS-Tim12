"""Routes of the trails module (docs/contracts/api/trails.md). Owner: C2 Kiki.

Routes only check access, validate the request and call a service (CLAUDE.md §6).
"""

from typing import Any, Final

from flask import Blueprint, Response, request

from app.auth.decorators import get_current_user, login_required, role_required
from app.common.errors import BadRequest, ValidationFailed
from app.common.pagination import parse_page_params, parse_sort
from app.common.responses import created, no_content, success, success_list
from app.social import services as social_services
from app.trails import services
from app.trails.models import Trail
from app.trails.schemas import (
    MAX_DATABASE_ID,
    TrailFilters,
    TrailFiltersSchema,
    TrailInput,
    TrailInputSchema,
    massif_object,
    trail_object,
    trail_summary_object,
)

bp = Blueprint("trails", __name__, url_prefix="/api")

IMAGE_FIELD: Final = "image"
# A larger number cannot exist in the database, so it is "not found" rather than a database error.
TRAIL_ID: Final = f"<int(max={MAX_DATABASE_ID}):trail_id>"


def _trail_input() -> TrailInput:
    try:
        body = request.get_json(force=True, silent=True)
    except RecursionError:  # deeply nested arrays or objects inside the size limit
        body = None
    if not isinstance(body, dict):
        raise BadRequest("The request body must be a JSON object.")
    result: TrailInput = TrailInputSchema().load(body)
    return result


def _trail_data(trail: Trail) -> Any:
    social = social_services.get_trail_social(trail.id, get_current_user().id)
    return trail_object(trail, services.get_trail_author(trail), social)


@bp.get("/massifs")
@login_required
def list_massifs() -> tuple[Response, int]:
    return success([massif_object(massif) for massif in services.list_massifs()])


@bp.post("/trails")
@role_required("author")
def create_trail() -> tuple[Response, int]:
    """Publish a trail (REQ-22 – REQ-24)."""
    trail = services.create_trail(get_current_user().id, _trail_input())
    return created(_trail_data(trail))


@bp.get("/trails")
@login_required
def list_trails() -> tuple[Response, int]:
    """Search, filter and page through the trails (REQ-23)."""
    filters: TrailFilters = TrailFiltersSchema().load(request.args)
    sort = parse_sort(request.args, services.LIST_SORT_FIELDS, services.DEFAULT_LIST_SORT)
    rows, meta = services.list_trails(filters, sort, parse_page_params(request.args))
    return success_list([trail_summary_object(row.trail, row.author, row.counts) for row in rows], meta)


@bp.get(f"/trails/{TRAIL_ID}")
@login_required
def get_trail(trail_id: int) -> tuple[Response, int]:
    return success(_trail_data(services.get_trail(trail_id)))


@bp.put(f"/trails/{TRAIL_ID}")
@role_required("author")
def update_trail(trail_id: int) -> tuple[Response, int]:
    """Replace a trail (REQ-25: only its author)."""
    author_id = get_current_user().id
    services.get_owned_trail(trail_id, author_id)  # 404 and 403 come before field errors
    return success(_trail_data(services.update_trail(trail_id, author_id, _trail_input())))


@bp.delete(f"/trails/{TRAIL_ID}")
@role_required("author")
def delete_trail(trail_id: int) -> tuple[str, int]:
    services.delete_trail(trail_id, get_current_user().id)
    return no_content()


@bp.put(f"/trails/{TRAIL_ID}/image")
@role_required("author")
def set_trail_image(trail_id: int) -> tuple[Response, int]:
    """Upload or replace the image of a trail (REQ-23)."""
    author_id = get_current_user().id
    services.get_owned_trail(trail_id, author_id)
    file = request.files.get(IMAGE_FIELD)
    if file is None:
        raise ValidationFailed(details={IMAGE_FIELD: ["Required."]})
    return success({"image_url": services.set_trail_image(trail_id, author_id, file)})


@bp.delete(f"/trails/{TRAIL_ID}/image")
@role_required("author")
def remove_trail_image(trail_id: int) -> tuple[str, int]:
    services.remove_trail_image(trail_id, get_current_user().id)
    return no_content()
