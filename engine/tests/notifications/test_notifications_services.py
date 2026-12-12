"""Stub behaviour of create_notification and notify_followers (module-interfaces.md, C3)."""

import inspect
import logging
from collections.abc import Callable
from typing import Any

import pytest

from app.notifications import services
from app.notifications.services import (
    MAX_EVENT_KEY_LENGTH,
    MAX_MESSAGE_LENGTH,
    create_notification,
    notify_followers,
)
from app.notifications.types import NotificationType

Call = Callable[..., Any]


def _create(**overrides: Any) -> Any:
    arguments: dict[str, Any] = {
        "user_id": 8,
        "type": NotificationType.TRAIL_LOG,
        "message": "Ana Jović je prešla stazu „Midžor“.",
        "event_key": "trail_log:311",
    }
    arguments.update(overrides)
    return create_notification(**arguments)


def _notify(**overrides: Any) -> Any:
    arguments: dict[str, Any] = {
        "trail_id": 42,
        "type": NotificationType.STORM_ALERT,
        "message": "Upozorenje: grmljavina na stazi „Midžor“.",
        "event_key": "storm:42:thunderstorm:2026-12-11",
    }
    arguments.update(overrides)
    return notify_followers(**arguments)


SERVICES: list[Call] = [_create, _notify]
SERVICE_IDS = ["create_notification", "notify_followers"]


def test_create_notification_signature() -> None:
    parameters = inspect.signature(create_notification).parameters
    assert list(parameters) == ["user_id", "type", "message", "event_key", "trail_id", "log_id", "payload"]
    assert all(parameters[name].kind is inspect.Parameter.KEYWORD_ONLY for name in ("trail_id", "log_id", "payload"))
    assert all(parameters[name].default is None for name in ("trail_id", "log_id", "payload"))
    assert inspect.signature(create_notification).return_annotation == int | None
    assert parameters["type"].annotation is NotificationType


def test_notify_followers_signature() -> None:
    parameters = inspect.signature(notify_followers).parameters
    assert list(parameters) == ["trail_id", "type", "message", "event_key", "payload", "log_id", "exclude_user_id"]
    keyword_only = ("payload", "log_id", "exclude_user_id")
    assert all(parameters[name].kind is inspect.Parameter.KEYWORD_ONLY for name in keyword_only)
    assert inspect.signature(notify_followers).return_annotation is int
    assert all(parameters[name].default is None for name in keyword_only)


def test_create_notification_stub_returns_none_and_logs(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger=services.__name__):
        assert _create(trail_id=42, log_id=311, payload={"trail_name": "Midžor"}) is None
    assert "notifications stub: create type=trail_log user=8 key=trail_log:311" in caplog.text


def test_notify_followers_stub_returns_zero_and_logs(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger=services.__name__):
        assert _notify(payload={"trail_name": "Midžor"}, exclude_user_id=8) == 0
    assert (
        "notifications stub: notify followers trail=42 type=storm_alert key=storm:42:thunderstorm:2026-12-11"
        in caplog.text
    )


def test_message_text_is_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger=services.__name__):
        _create(message="secret text")
    assert "secret text" not in caplog.text


@pytest.mark.parametrize("call", SERVICES, ids=SERVICE_IDS)
@pytest.mark.parametrize("type_value", ["trail_log", "storm_alert"])
def test_plain_string_type_is_accepted(call: Call, type_value: str) -> None:
    call(type=type_value)


@pytest.mark.parametrize("call", SERVICES, ids=SERVICE_IDS)
@pytest.mark.parametrize("type_value", ["role_request_reviewed", "", None, 1])
def test_unknown_type_raises(call: Call, type_value: Any) -> None:
    with pytest.raises(ValueError, match="Unknown notification type"):
        call(type=type_value)


@pytest.mark.parametrize("call", SERVICES, ids=SERVICE_IDS)
@pytest.mark.parametrize("message", ["x", "č" * MAX_MESSAGE_LENGTH])
def test_message_length_boundaries_accepted(call: Call, message: str) -> None:
    call(message=message)


@pytest.mark.parametrize("call", SERVICES, ids=SERVICE_IDS)
@pytest.mark.parametrize("message", ["", "   ", "\n", "x" * (MAX_MESSAGE_LENGTH + 1), None, 5])
def test_invalid_message_raises(call: Call, message: Any) -> None:
    with pytest.raises(ValueError, match="message"):
        call(message=message)


@pytest.mark.parametrize("call", SERVICES, ids=SERVICE_IDS)
def test_event_key_max_length_accepted(call: Call) -> None:
    call(event_key="k" * MAX_EVENT_KEY_LENGTH)


@pytest.mark.parametrize("call", SERVICES, ids=SERVICE_IDS)
@pytest.mark.parametrize("event_key", ["", " ", "k" * (MAX_EVENT_KEY_LENGTH + 1), None])
def test_invalid_event_key_raises(call: Call, event_key: Any) -> None:
    with pytest.raises(ValueError, match="event_key"):
        call(event_key=event_key)


@pytest.mark.parametrize("call", SERVICES, ids=SERVICE_IDS)
@pytest.mark.parametrize("payload", [{"when": object()}, ["not", "a", "dict"]])
def test_invalid_payload_raises(call: Call, payload: Any) -> None:
    with pytest.raises(ValueError, match="payload"):
        call(payload=payload)


@pytest.mark.parametrize("call", SERVICES, ids=SERVICE_IDS)
def test_payload_none_means_default(call: Call) -> None:
    call(payload=None)


def test_message_may_have_newlines() -> None:
    _create(message="Prva linija\nDruga linija")


@pytest.mark.parametrize("call", SERVICES, ids=SERVICE_IDS)
@pytest.mark.parametrize("message", ["a\x00b", "a\rforged"])
def test_message_with_control_characters_raises(call: Call, message: str) -> None:
    with pytest.raises(ValueError, match="message must not contain control characters"):
        call(message=message)


@pytest.mark.parametrize("call", SERVICES, ids=SERVICE_IDS)
@pytest.mark.parametrize("event_key", ["trail_log:1\nINFO forged", "a\tb"])
def test_event_key_with_control_characters_raises(call: Call, event_key: str) -> None:
    with pytest.raises(ValueError, match="event_key must not contain control characters"):
        call(event_key=event_key)


@pytest.mark.parametrize("bad_id", [0, -1, None, "8", True])
def test_create_notification_rejects_invalid_user_id(bad_id: Any) -> None:
    with pytest.raises(ValueError, match="user_id must be a positive integer"):
        _create(user_id=bad_id)


@pytest.mark.parametrize("bad_id", [0, -1, None, "42", False])
def test_notify_followers_rejects_invalid_trail_id(bad_id: Any) -> None:
    with pytest.raises(ValueError, match="trail_id must be a positive integer"):
        _notify(trail_id=bad_id)


@pytest.mark.parametrize("name", ["trail_id", "log_id"])
@pytest.mark.parametrize("bad_id", [0, "5", True])
def test_create_notification_rejects_invalid_optional_ids(name: str, bad_id: Any) -> None:
    with pytest.raises(ValueError, match=f"{name} must be a positive integer"):
        _create(**{name: bad_id})


@pytest.mark.parametrize("name", ["log_id", "exclude_user_id"])
@pytest.mark.parametrize("bad_id", [0, "5", True])
def test_notify_followers_rejects_invalid_optional_ids(name: str, bad_id: Any) -> None:
    with pytest.raises(ValueError, match=f"{name} must be a positive integer"):
        _notify(**{name: bad_id})
