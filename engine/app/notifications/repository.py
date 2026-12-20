"""SQL of the notifications module. No validation, no commits and no emits: ``services`` owns those.

``users``, ``trails`` and ``follows`` rows are only read (CLAUDE.md §5).
"""

from collections.abc import Sequence
from typing import Any, Final

from sqlalchemy import Integer, Row, Select, String, func, literal, select, update
from sqlalchemy.dialects.postgresql import JSONB, Insert, insert

from app.activity.models import Follow, TrailLog
from app.extensions import db
from app.notifications.models import Notification
from app.notifications.types import JsonDict
from app.trails.models import Trail

_CONFLICT_COLUMNS: Final = ("user_id", "event_key")


def _insert_new(statement: Insert) -> Sequence[Row[Any]]:
    """Run an insert that skips existing ``(user_id, event_key)`` pairs and return only the rows it wrote."""
    statement = statement.on_conflict_do_nothing(index_elements=_CONFLICT_COLUMNS)
    return db.session.execute(statement.returning(*Notification.__table__.c)).all()


def insert_one(values: dict[str, Any]) -> Row[Any] | None:
    rows = _insert_new(insert(Notification).values(**values))
    return rows[0] if rows else None


def insert_for_followers(
    trail_id: int,
    *,
    notification_type: str,
    message: str,
    event_key: str,
    payload: JsonDict,
    log_id: int | None,
    exclude_user_id: int | None,
) -> Sequence[Row[Any]]:
    """One ``INSERT ... SELECT`` over the followers of a trail."""
    followers = select(
        Follow.user_id,
        literal(notification_type, String),
        literal(trail_id, Integer),
        literal(log_id, Integer),
        literal(message, String),
        literal(payload, JSONB),
        literal(event_key, String),
    ).where(Follow.trail_id == trail_id)
    if exclude_user_id is not None:
        followers = followers.where(Follow.user_id != exclude_user_id)
    columns = ["user_id", "type", "trail_id", "log_id", "message", "payload", "event_key"]
    # Ordered so that two concurrent calls lock the unique index in the same order and cannot deadlock.
    return _insert_new(insert(Notification).from_select(columns, followers.order_by(Follow.user_id)))


def trail_exists(trail_id: int) -> bool:
    return db.session.scalar(select(Trail.id).where(Trail.id == trail_id)) is not None


def log_exists(log_id: int) -> bool:
    return db.session.scalar(select(TrailLog.id).where(TrailLog.id == log_id)) is not None


def unread_counts(user_ids: Sequence[int]) -> dict[int, int]:
    """Unread notifications per user, in one query. Users without any are not in the result."""
    statement = (
        select(Notification.user_id, func.count())
        .where(Notification.user_id.in_(user_ids), Notification.is_read.is_(False))
        .group_by(Notification.user_id)
    )
    return {row[0]: row[1] for row in db.session.execute(statement)}


def list_statement(user_id: int, *, unread_only: bool) -> Select[Any]:
    """A user's notifications, newest first."""
    statement = select(Notification).where(Notification.user_id == user_id)
    if unread_only:
        statement = statement.where(Notification.is_read.is_(False))
    return statement.order_by(Notification.created_at.desc(), Notification.id.desc())


def find_own(notification_id: int, user_id: int) -> Notification | None:
    statement = select(Notification).where(Notification.id == notification_id, Notification.user_id == user_id)
    return db.session.scalar(statement)


def mark_read(user_id: int, notification_id: int | None = None) -> int:
    """Mark the user's unread notifications (or only one) read and return how many changed.

    Already read rows are not touched, so their ``read_at`` stays. ``is_read`` and ``read_at`` change together
    (``ck_notifications_read_state``).
    """
    statement = update(Notification).where(Notification.user_id == user_id, Notification.is_read.is_(False))
    if notification_id is None:
        statement = statement.where(Notification.created_at <= func.now())  # up to the moment of the request
    else:
        statement = statement.where(Notification.id == notification_id)
    changed = statement.values(is_read=True, read_at=func.now()).returning(Notification.id)
    return len(db.session.execute(changed).all())
