"""Routes of the auth module: registration, login, logout (api/auth.md). Owner: C1 Musli.

Routes only validate the request and call a service (CLAUDE.md §6).
"""

from typing import Any

from flask import Blueprint, Response, request

from app.common.errors import BadRequest
from app.common.responses import created
from app.users.schemas import RegistrationSchema, UserSchema
from app.users.services import create_user

bp = Blueprint("auth", __name__, url_prefix="/api")


def json_object() -> dict[str, Any]:
    """The JSON body as an object. ``force`` ignores the Content-Type, so a wrong header still gets a 400, not a 415."""
    try:
        body = request.get_json(force=True, silent=True)
    except RecursionError:  # deeply nested arrays or objects inside the size limit
        body = None
    if not isinstance(body, dict):
        raise BadRequest("The request body must be a JSON object.")
    return body


@bp.post("/auth/register")
def register() -> tuple[Response, int]:
    """Create a hiker account (REQ-12, REQ-13). The user logs in afterwards; no token is returned."""
    new_user = RegistrationSchema().load(json_object())
    return created({"user": UserSchema().dump(create_user(new_user))})
