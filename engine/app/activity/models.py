"""Models of the activity module: traversal logs and followed trails (docs/contracts/db-schema.md, C3). Owner: C3 Nikola.

Parent tables (``users`` of C1, ``trails`` of C2) are referenced by name only, so this module imports nothing from them.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Final

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Identity, Index, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.activity.types import WeatherCondition
from app.extensions import db

if TYPE_CHECKING:
    # mypy cannot follow the generated ``db.Model``; for type checking it is the declarative base behind it.
    from app.extensions import Base as Model
else:
    Model = db.Model

MIN_DURATION_MIN: Final = 1
MAX_DURATION_MIN: Final = 7 * 24 * 60
MAX_DISTANCE_KM: Final = 1000

_WEATHER_VALUES: Final = ", ".join(f"'{condition.value}'" for condition in WeatherCondition)


class TrailLog(Model):
    """One traversal of a trail by a user (REQ-28 – REQ-31, REQ-54). Records and summits are derived, never stored."""

    __tablename__ = "trail_logs"

    id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    trail_id: Mapped[int] = mapped_column(Integer, ForeignKey("trails.id", ondelete="CASCADE"))
    traversed_on: Mapped[date] = mapped_column(Date)
    duration_min: Mapped[int] = mapped_column(Integer)
    distance_km: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    weather_condition: Mapped[str] = mapped_column(String(16))  # a WeatherCondition value
    image_url: Mapped[str | None] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint(f"duration_min BETWEEN {MIN_DURATION_MIN} AND {MAX_DURATION_MIN}", name="duration_min"),
        CheckConstraint(f"distance_km > 0 AND distance_km <= {MAX_DISTANCE_KM}", name="distance_km"),
        CheckConstraint(f"weather_condition IN ({_WEATHER_VALUES})", name="weather_condition"),
    )


# Declared after the class so that the descending columns can be written as column expressions.
Index("ix_trail_logs_trail_record", TrailLog.trail_id, TrailLog.duration_min, TrailLog.traversed_on, TrailLog.id)
Index("ix_trail_logs_trail_date", TrailLog.trail_id, TrailLog.traversed_on.desc(), TrailLog.id.desc())
Index("ix_trail_logs_user_trail", TrailLog.user_id, TrailLog.trail_id)


class Follow(Model):
    """A user follows a trail, at most once per pair (REQ-33, REQ-34, REQ-45)."""

    __tablename__ = "follows"

    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    trail_id: Mapped[int] = mapped_column(Integer, ForeignKey("trails.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_follows_trail_id", "trail_id"),)
