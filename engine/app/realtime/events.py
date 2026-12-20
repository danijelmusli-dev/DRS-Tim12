"""Socket.IO event names, rooms, the message-queue channel and event payloads.

Source of truth: docs/contracts/websocket-events.md. Every payload carries ``occurred_at`` (ISO 8601 UTC); it is
optional in the types below because ``emit_*`` adds it when the caller leaves it out.
"""

from enum import StrEnum
from typing import Final, Literal, NotRequired, TypeAlias, TypedDict

from app.activity.types import WeatherCondition
from app.notifications.types import JsonDict, NotificationType, StormAlertNotificationPayload

SOCKETIO_CHANNEL: Final = "socketio"
ADMINS_ROOM: Final = "admins"
USER_ROOM_PREFIX: Final = "user:"
TRAIL_ROOM_PREFIX: Final = "trail:"


def user_room(user_id: int) -> str:
    """Room with every open socket of one user (joined by the server on connect)."""
    return f"{USER_ROOM_PREFIX}{user_id}"


def trail_room(trail_id: int) -> str:
    """Room with the sockets that have the trail's detail page open (joined via ``trail.subscribe``)."""
    return f"{TRAIL_ROOM_PREFIX}{trail_id}"


class ServerEvent(StrEnum):
    """Server -> client events (websocket-events.md §5 and §7). The only values ``emit_*`` accepts."""

    ROLE_REQUEST_CREATED = "role_request.created"
    ROLE_REQUEST_REVIEWED = "role_request.reviewed"
    TRAIL_LOG_CREATED = "trail.log.created"
    NOTIFICATION_CREATED = "notification.created"
    STORM_ALERT = "storm.alert"


class ClientEvent(StrEnum):
    """Client -> server events (websocket-events.md §4). The only events a client may send."""

    TRAIL_SUBSCRIBE = "trail.subscribe"
    TRAIL_UNSUBSCRIBE = "trail.unsubscribe"


SERVER_EVENTS: Final[frozenset[str]] = frozenset(ServerEvent)
MAX_TRAIL_ROOMS_PER_SOCKET: Final = 20  # more trail.subscribe calls get VALIDATION_ERROR (websocket-events.md §4)


# --- §5.1 role_request.created (room: admins) -------------------------------------------------------------------


class RoleRequestUser(TypedDict):
    id: int
    first_name: str
    last_name: str
    email: str


class RoleRequestCreatedPayload(TypedDict):
    request_id: int
    user: RoleRequestUser
    status: Literal["pending"]
    created_at: str
    occurred_at: NotRequired[str]


# --- §5.2 role_request.reviewed (rooms: user:{requester_id} and admins) ------------------------------------------


class RoleRequestReviewedPayload(TypedDict):
    request_id: int
    user_id: int
    status: Literal["approved", "rejected"]
    rejection_reason: str | None  # None when status is "approved"
    reviewed_by: int
    reviewed_at: str
    occurred_at: NotRequired[str]


# --- §5.3 trail.log.created (room: trail:{trail_id}) -------------------------------------------------------------


class LogUser(TypedDict):
    id: int
    first_name: str
    last_name: str


class TrailLogEventLog(TypedDict):
    id: int
    user: LogUser
    traversed_on: str  # ISO date
    duration_min: int
    distance_km: float  # JSON number; the Decimal from the schema/model is converted before emitting
    weather_condition: WeatherCondition
    image_url: str | None
    created_at: str


class TrailLogCreatedPayload(TypedDict):
    trail_id: int
    log: TrailLogEventLog
    is_new_record: bool
    occurred_at: NotRequired[str]


# --- §5.4 notification.created (room: user:{user_id}) ------------------------------------------------------------


class NotificationObject(TypedDict):
    """Same shape as one item of ``GET /api/notifications`` (api/notifications.md)."""

    id: int
    type: NotificationType
    trail_id: int | None
    log_id: int | None
    message: str
    payload: JsonDict
    is_read: bool
    read_at: str | None
    created_at: str


class NotificationCreatedPayload(TypedDict):
    notification: NotificationObject
    unread_count: int
    occurred_at: NotRequired[str]


# --- §5.5 storm.alert (room: trail:{trail_id}) -------------------------------------------------------------------


class StormAlertPayload(StormAlertNotificationPayload):
    """The storm notification payload plus ``trail_id`` (module-interfaces.md, C4 "Storm worker")."""

    trail_id: int
    occurred_at: NotRequired[str]


# --- §4 client -> server acks ------------------------------------------------------------------------------------


SubscribeErrorCode: TypeAlias = Literal["NOT_FOUND", "VALIDATION_ERROR", "UNAUTHORIZED", "SERVICE_UNAVAILABLE"]


class SubscribeError(TypedDict):
    code: SubscribeErrorCode
    message: str


class SubscribeAck(TypedDict):
    ok: bool
    error: NotRequired[SubscribeError]
