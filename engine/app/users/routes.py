"""Routes of the users module: profile, admin users and author requests (api/users.md). Owner: C1 Musli.

Routes only validate the request and call a service (CLAUDE.md §6).
"""

import logging

from flask import Blueprint, Response, request
from redis.exceptions import RedisError

from app.auth.decorators import get_current_user, login_required, role_required
from app.auth.http import json_object, no_store
from app.auth.services import VerifiedToken, authenticate_token, logout
from app.common.errors import ValidationFailed
from app.common.pagination import parse_page_params, parse_sort
from app.common.responses import created, no_content, success, success_list
from app.users import admin, profile, role_requests
from app.users.models import MAX_ID
from app.users.schemas import (
    AdminRoleRequestSchema,
    ProfileUpdateSchema,
    RejectionSchema,
    RoleRequestListQuerySchema,
    RoleRequestSchema,
    UserListQuerySchema,
    UserSchema,
)

logger = logging.getLogger(__name__)

bp = Blueprint("users", __name__, url_prefix="/api")
bp.after_request(no_store)

AVATAR_FIELD = "image"
USER_ID = f"<int(min=1, max={MAX_ID}):user_id>"  # anything else is 404 before the view runs
REQUEST_ID = f"<int(min=1, max={MAX_ID}):request_id>"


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


# ----- Author request (REQ-14) -----


@bp.post("/users/me/author-request")
@role_required("hiker")
def create_author_request() -> tuple[Response, int]:
    """Ask the admins for the author role (REQ-14)."""
    author_request = role_requests.create_author_request(get_current_user().id)
    return created({"request": RoleRequestSchema().dump(author_request)})


@bp.get("/users/me/author-request")
@login_required
def get_author_request() -> tuple[Response, int]:
    """My latest author request, or ``null``."""
    author_request = role_requests.get_latest_request(get_current_user().id)
    data = None if author_request is None else RoleRequestSchema().dump(author_request)
    return success({"request": data})


# ----- Admin (REQ-15 - REQ-19) -----


@bp.get("/users")
@role_required("admin")
def list_users() -> tuple[Response, int]:
    """All accounts, filtered, sorted and paginated (REQ-15)."""
    user_filter = UserListQuerySchema().load(request.args)
    sort = parse_sort(request.args, admin.SORT_COLUMNS, admin.DEFAULT_SORT)
    users, meta = admin.list_users(user_filter, sort, parse_page_params(request.args))
    return success_list(UserSchema(many=True).dump(users), meta)


@bp.delete(f"/users/{USER_ID}")
@role_required("admin")
def delete_user(user_id: int) -> tuple[str, int]:
    """Delete an account and everything it owns (REQ-16)."""
    admin.delete_user(user_id, get_current_user().id)
    return no_content()


@bp.get("/admin/role-requests")
@role_required("admin")
def list_role_requests() -> tuple[Response, int]:
    """Author requests by status, for the admin list (REQ-17, REQ-19)."""
    status = RoleRequestListQuerySchema().load(request.args)
    items, meta = role_requests.list_requests(status, parse_page_params(request.args))
    return success_list(AdminRoleRequestSchema(many=True).dump(items), meta)


@bp.post(f"/admin/role-requests/{REQUEST_ID}/approve")
@role_required("admin")
def approve_role_request(request_id: int) -> tuple[Response, int]:
    """Approve: the requester becomes an author (REQ-17). The request has no body."""
    decided = role_requests.approve_request(request_id, get_current_user().id)
    return success({"request": AdminRoleRequestSchema().dump(decided)})


@bp.post(f"/admin/role-requests/{REQUEST_ID}/reject")
@role_required("admin")
def reject_role_request(request_id: int) -> tuple[Response, int]:
    """Reject with a required reason (REQ-17)."""
    reason = RejectionSchema().load(json_object())
    decided = role_requests.reject_request(request_id, get_current_user().id, reason)
    return success({"request": AdminRoleRequestSchema().dump(decided)})
