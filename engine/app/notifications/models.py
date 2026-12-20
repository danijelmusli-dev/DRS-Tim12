"""Model of the notifications module: stored notifications (docs/contracts/db-schema.md, C3). Owner: C3 Nikola.

``users`` (C1) and ``trails`` (C2) are referenced by name only, so this module imports nothing from them.
"""

from datetime import datetime
from typing import TYPE_CHECKING, Final

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db
from app.notifications.types import JsonDict, NotificationType

if TYPE_CHECKING:
    # mypy cannot follow the generated ``db.Model``; for type checking it is the declarative base behind it.
    from app.extensions import Base as Model
else:
    Model = db.Model

_TYPE_VALUES: Final = ", ".join(f"'{kind.value}'" for kind in NotificationType)


class Notification(Model):
    """One notification for one user, stored once per event (REQ-34, REQ-46, REQ-48, REQ-50)."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(32))  # a NotificationType value
    trail_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("trails.id", ondelete="CASCADE"))
    log_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("trail_logs.id", ondelete="SET NULL"))
    message: Mapped[str] = mapped_column(String(500))
    payload: Mapped[JsonDict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    event_key: Mapped[str] = mapped_column(String(200))
    is_read: Mapped[bool] = mapped_column(Boolean, server_default=false())
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        # Named in full: the naming convention would produce uq_notifications_user_id_event_key.
        UniqueConstraint("user_id", "event_key", name="uq_notifications_user_event_key"),
        CheckConstraint(f"type IN ({_TYPE_VALUES})", name="type"),
        CheckConstraint(
            "(is_read AND read_at IS NOT NULL) OR (NOT is_read AND read_at IS NULL)",
            name="read_state",
        ),
    )


Index("ix_notifications_user_unread", Notification.user_id, Notification.is_read, Notification.created_at.desc())
