"""Notification services: the only entry point for notifications (docs/contracts/module-interfaces.md, C3).

STUB (T-1.1): the functions validate their arguments and log, but store and emit nothing yet.
"""

import logging
from typing import Any, Final

from app.notifications.types import JsonDict, NotificationType
from app.realtime.validation import (
    ensure_json_object,
    ensure_optional_positive_id,
    ensure_positive_id,
    ensure_text,
)

logger = logging.getLogger(__name__)

MAX_MESSAGE_LENGTH: Final = 500  # notifications.message VARCHAR(500)
MAX_EVENT_KEY_LENGTH: Final = 200  # notifications.event_key VARCHAR(200)


def _validate_notification(
    type: Any,
    message: Any,
    event_key: Any,
    payload: JsonDict | None,
    ids: dict[str, int | None],
) -> NotificationType:
    """Check the arguments shared by both services and return the type as a ``NotificationType``.

    Beyond the contract's list, ids must be positive integers (or ``None`` where optional) and texts must not contain
    control characters: both are programming errors, reported as ``ValueError`` before anything is written or logged.
    """
    try:
        notification_type = NotificationType(type)
    except ValueError as error:
        raise ValueError(f"Unknown notification type: {type!r}") from error
    ensure_text(message, name="message", max_length=MAX_MESSAGE_LENGTH, allow_newlines=True)
    ensure_text(event_key, name="event_key", max_length=MAX_EVENT_KEY_LENGTH)
    for name, value in ids.items():
        ensure_optional_positive_id(value, name=name)
    if payload is not None:
        ensure_json_object(payload)
    return notification_type


def create_notification(
    user_id: int,
    type: NotificationType,
    message: str,
    event_key: str,
    *,
    trail_id: int | None = None,
    log_id: int | None = None,
    payload: JsonDict | None = None,
) -> int | None:
    """Store one notification for one user and, if it is new, emit ``notification.created`` to ``user:{user_id}``.

    Args:
        user_id: recipient.
        type: notification type.
        message: human readable text, 1–500 characters (already in its final form; the client does not translate it).
        event_key: idempotency key, unique per recipient (max 200 chars). See "Event keys" below.
        trail_id, log_id: optional references (shown as links in the UI).
        payload: extra JSON data for the UI (default ``{}``).

    Returns:
        The new notification id, or ``None`` if a notification with the same ``(user_id, event_key)`` already exists
        (nothing is written and nothing is emitted).

    Raises:
        ValueError: empty/too long message or event_key, unknown type.
        LookupError: ``user_id`` (or ``trail_id`` / ``log_id`` when given) does not exist.
        sqlalchemy.exc.OperationalError: database unavailable (propagates; the caller's job may retry).

    Idempotency: yes, by ``UNIQUE(user_id, event_key)`` with ``INSERT ... ON CONFLICT DO NOTHING``. Safe to call again
    after a crash or an RQ retry. Commits its own transaction; the emit happens after the commit.
    """
    ensure_positive_id(user_id, name="user_id")
    notification_type = _validate_notification(
        type, message, event_key, payload, {"trail_id": trail_id, "log_id": log_id}
    )
    # STUB (T-1.1): replaced in T-1.2 when the notifications model and migration (users/trails tables of C1/C2) exist.
    logger.info(
        "notifications stub: create type=%s user=%s key=%s",
        notification_type.value,
        user_id,
        event_key,
    )
    return None


def notify_followers(
    trail_id: int,
    type: NotificationType,
    message: str,
    event_key: str,
    *,
    payload: JsonDict | None = None,
    log_id: int | None = None,
    exclude_user_id: int | None = None,
) -> int:
    """Notify every follower of a trail: one stored notification each, then ``notification.created`` to each recipient.

    This is the only entry point for follower notifications in the system (work-split, C3). Offline followers see the
    stored notification on their next login (REQ-48).

    Args:
        trail_id: the followed trail.
        type: ``TRAIL_LOG`` (called by C3 after a new log) or ``STORM_ALERT`` (called by C4's storm worker).
        message: final text, 1–500 chars, same for every follower.
        event_key: idempotency key, the same for every follower of this event (uniqueness is per user).
        payload: extra JSON for the UI.
        log_id: set for ``TRAIL_LOG``.
        exclude_user_id: a follower who must not be notified (the user who logged the traversal).

    Returns:
        Number of notifications actually created (0 when there are no followers or every follower already had it).

    Raises:
        ValueError: invalid arguments (as in ``create_notification``).
        LookupError: the trail does not exist.
        sqlalchemy.exc.OperationalError: database unavailable.

    Idempotency: yes. All rows are written in one ``INSERT ... SELECT ... ON CONFLICT (user_id, event_key) DO NOTHING
    RETURNING`` statement, committed, then emitted only for the returned rows. A second call with the same ``event_key``
    writes and emits nothing.
    """
    ensure_positive_id(trail_id, name="trail_id")
    notification_type = _validate_notification(
        type, message, event_key, payload, {"log_id": log_id, "exclude_user_id": exclude_user_id}
    )
    # STUB (T-1.1): replaced in T-1.2 when the follows and notifications models (trails table of C2) exist.
    logger.info(
        "notifications stub: notify followers trail=%s type=%s key=%s",
        trail_id,
        notification_type.value,
        event_key,
    )
    return 0
