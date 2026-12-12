"""Notification idempotency keys (docs/contracts/module-interfaces.md, C3 "Event keys").

A key is unique per recipient (``UNIQUE(user_id, event_key)``), so every follower of one event gets the same key.
"""

from datetime import UTC, datetime
from typing import Final

from app.notifications.types import STORM_EVENT_TYPES
from app.realtime.validation import ensure_positive_id

TRAIL_LOG_KEY_PREFIX: Final = "trail_log"
STORM_KEY_PREFIX: Final = "storm"


def trail_log_event_key(log_id: int) -> str:
    """Key of the ``trail_log`` notification for one traversal log: ``trail_log:{log_id}``.

    Raises:
        ValueError: ``log_id`` is not a positive integer.
    """
    ensure_positive_id(log_id, name="log_id")
    return f"{TRAIL_LOG_KEY_PREFIX}:{log_id}"


def storm_event_key(trail_id: int, event_type: str, starts_at: datetime) -> str:
    """Key of a ``storm_alert`` notification: ``storm:{trail_id}:{event_type}:{YYYY-MM-DD}``.

    The date is the UTC date when the storm starts (decision W1), the same identity as C4's Redis dedupe key
    ``storm:sent:{trail_id}:{event_type}:{date}``.

    Args:
        trail_id: the trail the storm is expected on.
        event_type: ``thunderstorm``, ``strong_wind`` or ``heavy_precipitation`` (C4's ``StormEventType``).
        starts_at: timezone-aware start of the storm (any zone; converted to UTC).

    Raises:
        ValueError: non-positive ``trail_id``, unknown ``event_type``, or ``starts_at`` that is not an aware datetime.
    """
    ensure_positive_id(trail_id, name="trail_id")
    if not isinstance(event_type, str) or event_type not in STORM_EVENT_TYPES:
        raise ValueError(f"Unknown storm event type: {event_type!r}")
    if not isinstance(starts_at, datetime) or starts_at.tzinfo is None or starts_at.utcoffset() is None:
        raise ValueError(f"starts_at must be a timezone-aware datetime, got {starts_at!r}")
    # str.__str__ gives the plain value for a str-based enum member too (format() of a (str, Enum) gives "Cls.MEMBER").
    event_value = str.__str__(event_type)
    start_date = starts_at.astimezone(UTC).date().isoformat()
    return f"{STORM_KEY_PREFIX}:{trail_id}:{event_value}:{start_date}"
