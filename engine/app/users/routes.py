"""Routes of the users module: profile, admin users and author requests (api/users.md). Owner: C1 Musli.

Routes only validate the request and call a service (CLAUDE.md §6). This file grows with T-2.1 (profile) and T-2.2
(author requests, administration).
"""

import logging

from flask import Blueprint, Response, request
from redis.exceptions import RedisError

from app.auth.decorators import get_current_user, login_required
from app.auth.http import json_object, no_store
from app.auth.services import VerifiedToken, authenticate_token, logout
from app.common.errors import ValidationFailed
from app.common.responses import no_content, success
from app.users import profile
from app.users.schemas import ProfileUpdateSchema, UserSchema

logger = logging.getLogger(__name__)

bp = Blueprint("users", __name__, url_prefix="/api")
bp.after_request(no_store)

AVATAR_FIELD = "image"


def _revoke_session(verified: VerifiedToken) -> None:
    """Blacklist the token that made the request. The password is already changed, so a Redis outage must not turn
    the answer into an error: it is logged, and the old token then stays valid until it expires (users.md)."""
    try:
        logout(verified)
    except RedisError:
        logger.error("Password changed but the token could not be revoked", exc_info=True)


@bp.patch("/users/me")
def update_me() -> tuple[Response, int]:
    """Edit my profile; a password change also logs this token out (REQ-20)."""
    verified = authenticate_token()
    update = ProfileUpdateSchema().load(json_object())
    user, password_changed = profile.update_profile(verified.user.id, update)
    if password_changed:
        _revoke_session(verified)
    return success({"user": UserSchema().dump(user)})


@bp.put("/users/me/avatar")
@login_required
def put_avatar() -> tuple[Response, int]:
    """Set my profile picture (REQ-21)."""
    file = request.files.get(AVATAR_FIELD)
    if file is None:
        raise ValidationFailed(details={AVATAR_FIELD: ["Required."]})
    user = profile.set_avatar(get_current_user().id, file)
    return success({"user": UserSchema().dump(user)})


@bp.delete("/users/me/avatar")
@login_required
def delete_avatar() -> tuple[str, int]:
    """Remove my profile picture (REQ-21)."""
    profile.remove_avatar(get_current_user().id)
    return no_content()
