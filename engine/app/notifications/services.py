"""Notification services: the only entry point for notifications (docs/contracts/module-interfaces.md, C3).

They work in a request and outside one (RQ and storm worker); an app context is enough. Rows are committed first and
only then announced with ``notification.created``: the stored row is the source of truth (REQ-48), the event is a
best-effort UI signal. Messages and payloads are personal data and are never logged.
"""

import logging
from collections.abc import Callable, Sequence
from typing import Any, Final

from rq.timeouts import JobTimeoutException
from sqlalchemy import Row
from sqlalchemy.exc import IntegrityError, SQLAlchemyError, StatementError

from app.common.errors import NotFound
from app.common.pagination import PageMeta, PageParams, paginate
from app.extensions import db
from app.notifications import repository
from app.notifications.models import Notification
from app.notifications.schemas import serialize_notification
from app.notifications.types import JsonDict, NotificationType
from app.realtime.emit import emit_to_user, is_queue_reachable
from app.realtime.events import NotificationCreatedPayload, ServerEvent
from app.realtime.validation import (
    ensure_json_object,
    ensure_optional_positive_id,
    ensure_positive_id,
    ensure_text,
)

logger = logging.getLogger(__name__)

MAX_MESSAGE_LENGTH: Final = 500  # notifications.message VARCHAR(500)
MAX_EVENT_KEY_LENGTH: Final = 200  # notifications.event_key VARCHAR(200)
MAX_ID: Final = 2**31 - 1  # ids are PostgreSQL INTEGER; a larger one cannot exist

# Foreign key violated -> what the caller referred to does not exist.
_MISSING_REFERENCES: Final = {
    "fk_notifications_user_id_users": "user",
    "fk_notifications_trail_id_trails": "trail",
    "fk_notifications_log_id_trail_logs": "log",
}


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
        if _contains_nul(payload):
            raise ValueError("payload must not contain NUL characters")  # PostgreSQL cannot store them in JSONB
    return notification_type


def _contains_nul(value: Any) -> bool:
    if isinstance(value, str):
        return "\x00" in value
    if isinstance(value, dict):
        return any(_contains_nul(item) for pair in value.items() for item in pair)
    if isinstance(value, list):
        return any(_contains_nul(item) for item in value)
    return False


def _ensure_possible_ids(**ids: int | None) -> None:
    for name, value in ids.items():
        if value is not None and value > MAX_ID:
            raise LookupError(f"{name} {value} does not exist")


def _missing_reference(error: IntegrityError) -> str | None:
    """What a foreign key violation says is missing, or ``None`` for any other integrity error."""
    constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
    return _MISSING_REFERENCES.get(str(constraint))


def _commit[T](write: Callable[[], T]) -> T:
    """Run ``write`` and commit. On any database error the session is rolled back, so the caller can keep using it.

    Errors that propagate (to a job log, for example) no longer print the bound parameters: they hold the message and
    the payload, which are personal data.
    """
    try:
        result = write()
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        missing = _missing_reference(error)
        if missing is None:
            error.hide_parameters = True
            raise
        # ``from None``: the database message quotes the whole row (personal data).
        raise LookupError(f"The {missing} of this notification does not exist") from None
    except SQLAlchemyError as error:
        db.session.rollback()
        if isinstance(error, StatementError):
            error.hide_parameters = True
        raise
    return result


def _announce(rows: Sequence[Row[Any]]) -> None:
    """Send ``notification.created`` for committed rows. A failure is logged: the rows are stored either way.

    Each send can block for seconds while Redis is down, so the rest are skipped once the queue stops answering. In the
    web process this also skips recipients connected to this very server, whom python-socketio could still reach: one
    request must not block for seconds per follower, and they see the stored notification on the next fetch.
    """
    if not rows:
        return
    try:
        counts = repository.unread_counts([row.user_id for row in rows])
        db.session.commit()  # end the read transaction; a worker may stay idle for long after this
    except SQLAlchemyError as error:
        db.session.rollback()
        logger.error("Could not announce %d notifications: %s", len(rows), type(error).__name__)  # noqa: TRY400
        return
    for position, row in enumerate(rows):
        if position > 0 and not is_queue_reachable():
            logger.error("Redis is unreachable: %d notifications are stored but not announced", len(rows) - position)
            return
        notification = serialize_notification(row)
        event: NotificationCreatedPayload = {
            "notification": notification,
            "unread_count": counts.get(row.user_id, 0),
            "occurred_at": notification["created_at"],
        }
        try:
            emit_to_user(row.user_id, ServerEvent.NOTIFICATION_CREATED, dict(event))
        except JobTimeoutException:
            raise  # RQ's time limit for the whole job, not a failure of this recipient
        except Exception as error:  # one recipient must not stop the others, nor fail the committed write
            logger.error("Could not announce notification %d: %s", row.id, type(error).__name__)  # noqa: TRY400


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
    _ensure_possible_ids(user_id=user_id, trail_id=trail_id, log_id=log_id)
    values = {
        "user_id": user_id,
        "type": notification_type.value,
        "trail_id": trail_id,
        "log_id": log_id,
        "message": message,
        "event_key": event_key,
        "payload": payload or {},
    }
    row = _commit(lambda: repository.insert_one(values))
    if row is None:
        return None
    _announce([row])
    return int(row.id)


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
        LookupError: the trail (or ``log_id`` when given) does not exist.
        sqlalchemy.exc.OperationalError: database unavailable.

    Idempotency: yes. All rows are written in one ``INSERT ... SELECT ... ON CONFLICT (user_id, event_key) DO NOTHING
    RETURNING`` statement, committed, then emitted only for the returned rows. A second call with the same ``event_key``
    writes and emits nothing.
    """
    ensure_positive_id(trail_id, name="trail_id")
    notification_type = _validate_notification(
        type, message, event_key, payload, {"log_id": log_id, "exclude_user_id": exclude_user_id}
    )
    _ensure_possible_ids(trail_id=trail_id, log_id=log_id)
    if exclude_user_id is not None and exclude_user_id > MAX_ID:
        exclude_user_id = None  # no such user, so nobody is excluded

    def write() -> Sequence[Row[Any]]:
        rows = repository.insert_for_followers(
            trail_id,
            notification_type=notification_type.value,
            message=message,
            event_key=event_key,
            payload=payload or {},
            log_id=log_id,
            exclude_user_id=exclude_user_id,
        )
        # With no row written no foreign key was checked, so a wrong id would look like "nobody to notify".
        if not rows:
            if not repository.trail_exists(trail_id):
                raise LookupError("The trail of this notification does not exist")
            if log_id is not None and not repository.log_exists(log_id):
                raise LookupError("The log of this notification does not exist")
        return rows

    try:
        rows = _commit(write)
    except LookupError:
        db.session.rollback()
        raise
    _announce(rows)
    return len(rows)


def unread_count(user_id: int) -> int:
    """How many notifications of the user are unread (the bell counter)."""
    return repository.unread_counts([user_id]).get(user_id, 0)


def list_notifications(user_id: int, params: PageParams, *, unread_only: bool) -> tuple[list[Notification], PageMeta]:
    """One page of the user's notifications, newest first."""
    return paginate(repository.list_statement(user_id, unread_only=unread_only), params)


def mark_notification_read(notification_id: int, user_id: int) -> Notification:
    """Mark one of the user's notifications read. Repeating it keeps the first ``read_at``.

    Raises:
        NotFound: no such notification, or it belongs to someone else (the two look the same on purpose).
    """
    if notification_id > MAX_ID:
        raise NotFound
    _commit(lambda: repository.mark_read(user_id, notification_id))
    notification = repository.find_own(notification_id, user_id)
    if notification is None:
        raise NotFound
    return notification


def mark_all_notifications_read(user_id: int) -> int:
    """Mark every unread notification of the user read and return how many there were."""
    return _commit(lambda: repository.mark_read(user_id))
