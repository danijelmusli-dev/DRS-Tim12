"""Stub behaviour of emit_to_user / emit_to_admins / emit_to_trail (module-interfaces.md, C3)."""

import inspect
import logging
import math
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest

from app.realtime import emit
from app.realtime.emit import emit_to_admins, emit_to_trail, emit_to_user
from app.realtime.events import ServerEvent

VALID_PAYLOAD = {"trail_id": 42, "trail_name": "Šar-planina", "occurred_at": "2026-12-10T12:30:00Z"}

EMITTERS: list[tuple[str, Callable[[str, dict[str, Any]], None], str]] = [
    ("user", lambda event, payload: emit_to_user(5, event, payload), "user:5"),
    ("admins", emit_to_admins, "admins"),
    ("trail", lambda event, payload: emit_to_trail(42, event, payload), "trail:42"),
]
IDS = [name for name, _, _ in EMITTERS]


def test_signatures_match_contract() -> None:
    assert str(inspect.signature(emit_to_user)) == "(user_id: int, event: str, payload: dict[str, typing.Any]) -> None"
    assert str(inspect.signature(emit_to_admins)) == "(event: str, payload: dict[str, typing.Any]) -> None"
    assert (
        str(inspect.signature(emit_to_trail)) == "(trail_id: int, event: str, payload: dict[str, typing.Any]) -> None"
    )


@pytest.mark.parametrize(("name", "send", "room"), EMITTERS, ids=IDS)
@pytest.mark.parametrize("event", list(ServerEvent))
def test_every_known_event_returns_none_and_logs_room(
    caplog: pytest.LogCaptureFixture,
    name: str,
    send: Callable[[str, dict[str, Any]], None],
    room: str,
    event: ServerEvent,
) -> None:
    with caplog.at_level(logging.INFO, logger=emit.__name__):
        send(event, dict(VALID_PAYLOAD))  # returns None (checked by mypy)
    assert f"realtime stub: emit {event.value} to {room}" in caplog.text


@pytest.mark.parametrize(("name", "send", "room"), EMITTERS, ids=IDS)
def test_plain_string_event_is_accepted(name: str, send: Callable[[str, dict[str, Any]], None], room: str) -> None:
    send("storm.alert", {})


def test_log_contains_payload_keys_but_not_values(caplog: pytest.LogCaptureFixture) -> None:
    payload = {"user": {"email": "marko@example.com"}, "request_id": 987654321}
    with caplog.at_level(logging.INFO, logger=emit.__name__):
        emit_to_admins("role_request.created", payload)
    assert "request_id" in caplog.text
    assert "user" in caplog.text
    assert "marko@example.com" not in caplog.text
    assert "987654321" not in caplog.text


@pytest.mark.parametrize(("name", "send", "room"), EMITTERS, ids=IDS)
@pytest.mark.parametrize("event", ["storm_alert", "trail.subscribe", "", "STORM.ALERT", "storm.alert "])
def test_unknown_event_raises(name: str, send: Callable[[str, dict[str, Any]], None], room: str, event: str) -> None:
    with pytest.raises(ValueError, match=r"Unknown Socket\.IO event"):
        send(event, {})


@pytest.mark.parametrize(("name", "send", "room"), EMITTERS, ids=IDS)
@pytest.mark.parametrize(
    "payload",
    [
        {"at": datetime(2026, 12, 10, tzinfo=UTC)},
        {"ids": {1, 2}},
        {"raw": b"bytes"},
        {"value": math.nan},
        {"value": math.inf},
        {"nested": {"deep": [object()]}},
    ],
    ids=["datetime", "set", "bytes", "nan", "inf", "object"],
)
def test_non_json_payload_raises(
    name: str, send: Callable[[str, dict[str, Any]], None], room: str, payload: dict[str, Any]
) -> None:
    with pytest.raises(ValueError, match="not JSON-serialisable"):
        send("storm.alert", payload)


@pytest.mark.parametrize("event", [None, ["storm.alert"], 1])
def test_non_string_event_raises_value_error(event: Any) -> None:
    with pytest.raises(ValueError, match=r"Unknown Socket\.IO event"):
        emit_to_admins(event, {})


@pytest.mark.parametrize("bad_id", [0, -1, None, "42", True, 4.0])
def test_invalid_room_id_raises(bad_id: Any) -> None:
    with pytest.raises(ValueError, match="user_id must be a positive integer"):
        emit_to_user(bad_id, "notification.created", {})
    with pytest.raises(ValueError, match="trail_id must be a positive integer"):
        emit_to_trail(bad_id, "storm.alert", {})


@pytest.mark.parametrize("payload", [None, [], "text", 1])
def test_payload_must_be_a_dict(payload: Any) -> None:
    with pytest.raises(ValueError, match="must be a dict"):
        emit_to_admins("storm.alert", payload)


def test_unknown_event_is_reported_before_payload_problems() -> None:
    with pytest.raises(ValueError, match=r"Unknown Socket\.IO event"):
        emit_to_admins("nope", {"bad": {1}})
