"""Routes of the notifications module: notification list and read state (api/notifications.md). Owner: C3 Nikola.

Routes only validate the request and call a service (CLAUDE.md §6). Every route works on the caller's own rows.
"""

from typing import Any

from flask import Blueprint, Response, jsonify, request

from app.auth.decorators import get_current_user, login_required
from app.common.pagination import PageMeta, parse_page_params
from app.common.responses import success, success_list
from app.notifications import services
from app.notifications.schemas import ListQuerySchema, serialize_notification

# Imported for its side effect: it registers C3's Socket.IO handlers. The factory imports every blueprint, so this
# happens before ``create_app`` binds Socket.IO, without changing the factory (owner C4).
from app.realtime import handlers  # noqa: F401

bp = Blueprint("notifications", __name__, url_prefix="/api")


class _ListMeta(PageMeta):
    unread_count: int


@bp.after_request
def no_store(response: Response) -> Response:
    """Personal data must not be kept by a browser or proxy cache."""
    response.headers["Cache-Control"] = "no-store"
    return response


def _with_unread_count(data: Any, unread_count: int) -> tuple[Response, int]:
    return jsonify({"data": data, "meta": {"unread_count": unread_count}}), 200


@bp.get("/notifications")
@login_required
def list_notifications() -> tuple[Response, int]:
    """The caller's notifications, newest first (REQ-48)."""
    user_id = get_current_user().id
    query = ListQuerySchema().load(request.args)
    params = parse_page_params(request.args)
    items, page = services.list_notifications(user_id, params, unread_only=query["unread_only"] == "true")
    meta: _ListMeta = {**page, "unread_count": services.unread_count(user_id)}
    return success_list([serialize_notification(item) for item in items], meta)


@bp.get("/notifications/unread-count")
@login_required
def unread_count() -> tuple[Response, int]:
    """The bell counter."""
    return success({"unread_count": services.unread_count(get_current_user().id)})


@bp.patch("/notifications/<int:notification_id>/read")
@login_required
def mark_read(notification_id: int) -> tuple[Response, int]:
    """Mark one of the caller's notifications read."""
    user_id = get_current_user().id
    notification = serialize_notification(services.mark_notification_read(notification_id, user_id))
    return _with_unread_count(notification, services.unread_count(user_id))


@bp.patch("/notifications/read-all")
@login_required
def mark_all_read() -> tuple[Response, int]:
    """Mark all of the caller's notifications read."""
    user_id = get_current_user().id
    updated = services.mark_all_notifications_read(user_id)
    return success({"updated": updated, "unread_count": services.unread_count(user_id)})
