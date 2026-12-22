"""Routes of the activity module: traversal log, trail record and following (api/activity.md). Owner: C3 Nikola.

Routes check access, validate the request and call a service (CLAUDE.md §6). The author-profile route is added in T-3.4.
The order of checks is: token (401), existence (404), ownership (403), input (400 / 422).
"""

from typing import Any, Final

from flask import Blueprint, Response, jsonify, request

from app.activity import follows, services  # also imports the models, so their tables are on db.metadata for Alembic
from app.activity.references import ensure_trail_exists
from app.activity.schemas import (
    MAX_DATABASE_ID,
    LogCreateSchema,
    LogUpdateSchema,
    serialize_follow,
    serialize_followed,
    serialize_log,
)
from app.auth.decorators import get_current_user, login_required
from app.common.errors import BadRequest, ValidationFailed
from app.common.pagination import parse_page_params
from app.common.responses import no_content, success, success_list

bp = Blueprint("activity", __name__, url_prefix="/api")

# No ``max`` on the converters: Werkzeug then answers 405 instead of 404 for a too large id when the same path has other
# methods. The services turn an id beyond the database range into 404 themselves.
TRAIL_ID: Final = "<int:trail_id>"
LOG_ID: Final = "<int:log_id>"
MULTIPART: Final = "multipart/form-data"


def _single_values(multi: Any, where: str) -> dict[str, Any]:
    """Form fields or files as a dict. A field sent twice is an error, never silently the first or the last."""
    values: dict[str, Any] = {}
    for key in multi:
        sent = multi.getlist(key)
        if len(sent) > 1:
            raise ValidationFailed(details={key: [f"Sent more than once in the {where}."]})
        values[key] = sent[0]
    return values


def _payload() -> dict[str, Any]:
    """The request body as one dict: multipart form and files together, otherwise a JSON object."""
    if request.mimetype == MULTIPART:
        fields = _single_values(request.form, "form")
        files = _single_values(request.files, "files")
        repeated = sorted(fields.keys() & files.keys())
        if repeated:
            raise ValidationFailed(details={key: ["Sent both as a field and as a file."] for key in repeated})
        return {**fields, **files}
    try:
        body = request.get_json(force=True, silent=True)
    except RecursionError:  # deeply nested arrays or objects inside the size limit
        body = None
    if not isinstance(body, dict):
        raise BadRequest("The request body must be a JSON object.")
    return body


def _trail_id_filter() -> int | None:
    raw = request.args.get("trail_id")
    if raw is None:
        return None
    if not (raw.isascii() and raw.isdigit()) or not 1 <= int(raw) <= MAX_DATABASE_ID:
        raise ValidationFailed(details={"trail_id": ["Must be a positive whole number."]})
    return int(raw)


@bp.post(f"/trails/{TRAIL_ID}/logs")
@login_required
def create_log(trail_id: int) -> tuple[Response, int]:
    """Log a traversal of a trail (REQ-28)."""
    ensure_trail_exists(trail_id)  # 404 comes before field errors
    data = LogCreateSchema().load(_payload())
    created = services.create_log(get_current_user().id, trail_id, data)
    body = {"data": serialize_log(created.entry), "meta": {"is_new_record": created.is_new_record}}
    return jsonify(body), 201


@bp.get(f"/trails/{TRAIL_ID}/logs")
@login_required
def list_trail_logs(trail_id: int) -> tuple[Response, int]:
    """The traversals of one trail, newest first (REQ-30)."""
    entries, meta = services.list_trail_logs(trail_id, parse_page_params(request.args))
    return success_list([serialize_log(entry) for entry in entries], meta)


@bp.get(f"/trails/{TRAIL_ID}/record")
@login_required
def get_trail_record(trail_id: int) -> tuple[Response, int]:
    """The fastest traversal of the trail, or null (REQ-31)."""
    record = services.get_trail_record(trail_id)
    return success(None if record is None else serialize_log(record))


@bp.get("/logs/me")
@login_required
def list_my_logs() -> tuple[Response, int]:
    """The user's own traversals, newest first (REQ-29)."""
    params = parse_page_params(request.args)
    entries, meta = services.list_user_logs(get_current_user().id, params, _trail_id_filter())
    return success_list([serialize_log(entry) for entry in entries], meta)


@bp.get(f"/logs/{LOG_ID}")
@login_required
def get_log(log_id: int) -> tuple[Response, int]:
    return success(serialize_log(services.get_log(log_id)))


@bp.patch(f"/logs/{LOG_ID}")
@login_required
def update_log(log_id: int) -> tuple[Response, int]:
    """Change the user's own log (REQ-29): only the owner, an admin included."""
    user_id = get_current_user().id
    services.get_owned_log(log_id, user_id)  # 404 and 403 come before field errors and before any image is stored
    data = LogUpdateSchema().load(_payload())
    return success(serialize_log(services.update_log(log_id, user_id, data)))


@bp.delete(f"/logs/{LOG_ID}")
@login_required
def delete_log(log_id: int) -> tuple[str, int]:
    services.delete_log(log_id, get_current_user().id)
    return no_content()


@bp.put(f"/trails/{TRAIL_ID}/follow")
@login_required
def follow_trail(trail_id: int) -> tuple[Response, int]:
    """Follow a trail (REQ-33). Idempotent; every logged-in user may, the trail's author too."""
    return success(serialize_follow(follows.follow_trail(get_current_user().id, trail_id)))


@bp.delete(f"/trails/{TRAIL_ID}/follow")
@login_required
def unfollow_trail(trail_id: int) -> tuple[Response, int]:
    """Stop following a trail (REQ-33). Idempotent."""
    return success(serialize_follow(follows.unfollow_trail(get_current_user().id, trail_id)))


@bp.get(f"/trails/{TRAIL_ID}/follow")
@login_required
def get_follow_state(trail_id: int) -> tuple[Response, int]:
    return success(serialize_follow(follows.get_follow_state(get_current_user().id, trail_id)))


@bp.get("/follows/me")
@login_required
def list_my_follows() -> tuple[Response, int]:
    """The trails the user follows, the newest follow first (REQ-33)."""
    entries, meta = follows.list_followed_by(get_current_user().id, parse_page_params(request.args))
    return success_list([serialize_followed(entry) for entry in entries], meta)
