"""Shared notification types (docs/contracts/module-interfaces.md, C3 "Shared types").

The payload shapes per type follow docs/contracts/api/notifications.md ("Payload by type").
"""

from enum import StrEnum
from typing import Any, Final, Literal, TypeAlias, TypedDict, get_args

JsonDict: TypeAlias = dict[str, Any]


class NotificationType(StrEnum):
    TRAIL_LOG = "trail_log"  # someone logged a traversal of a followed trail (REQ-34)
    STORM_ALERT = "storm_alert"  # storm expected on a followed trail (REQ-46)


class RealtimeUnavailable(Exception):
    """The Socket.IO message queue (Redis) could not be reached. Never raised by emit_* (they log instead)."""


# Values of C4's ``StormEventType`` (engine/app/weather/types.py). C4's StrEnum members are ``str``, so they can be
# passed wherever this alias is expected without C3 importing the weather module. A plain alias (not the ``type``
# statement) so that ``get_args`` can read the values.
StormEventTypeValue: TypeAlias = Literal["thunderstorm", "strong_wind", "heavy_precipitation"]
STORM_EVENT_TYPES: Final[frozenset[str]] = frozenset(get_args(StormEventTypeValue))


class LoggedBy(TypedDict):
    id: int
    first_name: str
    last_name: str


class TrailLogNotificationPayload(TypedDict):
    """``payload`` of a ``trail_log`` notification."""

    trail_name: str
    log_id: int
    logged_by: LoggedBy
    duration_min: int


class StormAlertNotificationPayload(TypedDict):
    """``payload`` of a ``storm_alert`` notification. Timestamps are ISO 8601 UTC."""

    trail_name: str
    event_type: StormEventTypeValue
    starts_at: str
    ends_at: str
