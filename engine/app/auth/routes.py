"""Routes of the auth module: registration, login, logout (api/auth.md). Owner: C1 Musli.

Routes only validate the request and call a service (CLAUDE.md §6).
"""

from typing import Any

from flask import Blueprint, Response, request

from app.auth import services
from app.auth.decorators import get_current_user, login_required
from app.auth.schemas import LoginSchema
from app.common.errors import BadRequest, Unauthorized
from app.common.responses import created, no_content, success
from app.users.schemas import RegistrationSchema, UserSchema
from app.users.services import create_user, get_user

bp = Blueprint("auth", __name__, url_prefix="/api")


@bp.after_request
def no_store(response: Response) -> Response:
    """Tokens and personal data must not be kept by a browser or proxy cache."""
    response.headers["Cache-Control"] = "no-store"
    return response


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


@bp.post("/auth/login")
def login() -> tuple[Response, int]:
    """Log in with email and password (REQ-08, REQ-09, REQ-10)."""
    credentials = LoginSchema().load(json_object())
    result = services.login(credentials["email"], credentials["password"])
    return success(
        {
            "access_token": result.access_token,
            "token_type": "Bearer",
            "expires_in": result.expires_in,
            "user": UserSchema().dump(result.user),
        }
    )


@bp.post("/auth/logout")
def logout() -> tuple[str, int]:
    """Revoke the token of this request (REQ-11)."""
    services.logout(services.authenticate_token())
    return no_content()


@bp.get("/auth/me")
@login_required
def me() -> tuple[Response, int]:
    """The logged-in user."""
    user = get_user(get_current_user().id)
    if user is None:  # deleted between the token check and this query
        raise Unauthorized
    return success({"user": UserSchema().dump(user)})
