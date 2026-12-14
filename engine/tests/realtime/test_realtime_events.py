"""Event names, rooms and payload types match docs/contracts/websocket-events.md."""

from typing import get_type_hints

from app.notifications.types import NotificationType
from app.realtime.events import (
    ADMINS_ROOM,
    SERVER_EVENTS,
    SOCKETIO_CHANNEL,
    ClientEvent,
    NotificationCreatedPayload,
    NotificationObject,
    RoleRequestCreatedPayload,
    RoleRequestReviewedPayload,
    ServerEvent,
    StormAlertPayload,
    TrailLogCreatedPayload,
    TrailLogEventLog,
    trail_room,
    user_room,
)


def test_channel_and_rooms_match_contract() -> None:
    assert SOCKETIO_CHANNEL == "socketio"
    assert ADMINS_ROOM == "admins"
    assert user_room(5) == "user:5"
    assert trail_room(42) == "trail:42"


def test_server_events_are_exactly_the_five_documented() -> None:
    assert set(SERVER_EVENTS) == {
        "role_request.created",
        "role_request.reviewed",
        "trail.log.created",
        "notification.created",
        "storm.alert",
    }
    assert ServerEvent.STORM_ALERT.value == "storm.alert"
    assert isinstance(ServerEvent.STORM_ALERT, str)


def test_client_events() -> None:
    assert {event.value for event in ClientEvent} == {"trail.subscribe", "trail.unsubscribe"}
    assert not SERVER_EVENTS & {event.value for event in ClientEvent}


def _keys(typed_dict: type) -> set[str]:
    return set(get_type_hints(typed_dict))


def test_role_request_created_payload_keys() -> None:
    assert _keys(RoleRequestCreatedPayload) == {"request_id", "user", "status", "created_at", "occurred_at"}
    assert RoleRequestCreatedPayload.__optional_keys__ == frozenset({"occurred_at"})


def test_role_request_reviewed_payload_keys() -> None:
    assert _keys(RoleRequestReviewedPayload) == {
        "request_id",
        "user_id",
        "status",
        "rejection_reason",
        "reviewed_by",
        "reviewed_at",
        "occurred_at",
    }


def test_trail_log_created_payload_keys() -> None:
    assert _keys(TrailLogCreatedPayload) == {"trail_id", "log", "is_new_record", "occurred_at"}
    assert _keys(TrailLogEventLog) == {
        "id",
        "user",
        "traversed_on",
        "duration_min",
        "distance_km",
        "weather_condition",
        "image_url",
        "created_at",
    }


def test_notification_created_payload_keys() -> None:
    assert _keys(NotificationCreatedPayload) == {"notification", "unread_count", "occurred_at"}
    assert _keys(NotificationObject) == {
        "id",
        "type",
        "trail_id",
        "log_id",
        "message",
        "payload",
        "is_read",
        "read_at",
        "created_at",
    }
    assert "event_key" not in _keys(NotificationObject)  # internal, never sent to the client


def test_storm_alert_payload_keys() -> None:
    assert _keys(StormAlertPayload) == {
        "trail_id",
        "trail_name",
        "event_type",
        "starts_at",
        "ends_at",
        "occurred_at",
    }
    assert StormAlertPayload.__required_keys__ == frozenset(
        {"trail_id", "trail_name", "event_type", "starts_at", "ends_at"}
    )


def test_notification_object_accepts_enum_type() -> None:
    notification: NotificationObject = {
        "id": 1,
        "type": NotificationType.STORM_ALERT,
        "trail_id": 42,
        "log_id": None,
        "message": "Upozorenje",
        "payload": {},
        "is_read": False,
        "read_at": None,
        "created_at": "2026-12-10T12:30:00Z",
    }
    assert notification["type"] == "storm_alert"
