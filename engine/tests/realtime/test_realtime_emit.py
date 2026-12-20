"""emit_to_user / emit_to_admins / emit_to_trail / disconnect_user (module-interfaces.md, C3)."""

import inspect
import logging
import math
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest

from app.realtime import emit
from app.realtime.control import DISCONNECT_CONTROL_EVENT
from app.realtime.emit import disconnect_user, emit_to_admins, emit_to_trail, emit_to_user
from app.realtime.events import SERVER_EVENTS, ServerEvent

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


class Recorder:
    """Stands in for a ``SocketIO`` instance and records what would be sent."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, dict[str, Any], str]] = []

    def emit(self, event: str, payload: dict[str, Any], *, to: str) -> None:
        self.sent.append((event, payload, to))


@pytest.fixture(autouse=True)
def recorder(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    fake = Recorder()
    monkeypatch.setattr(emit, "_sender", lambda: fake)
    return fake


@pytest.mark.parametrize(("name", "send", "room"), EMITTERS, ids=IDS)
@pytest.mark.parametrize("event", list(ServerEvent))
def test_every_known_event_is_sent_to_its_room(
    recorder: Recorder,
    name: str,
    send: Callable[[str, dict[str, Any]], None],
    room: str,
    event: ServerEvent,
) -> None:
    send(event, dict(VALID_PAYLOAD))  # returns None (checked by mypy)
    assert recorder.sent == [(event, VALID_PAYLOAD, room)]


@pytest.mark.parametrize(("name", "send", "room"), EMITTERS, ids=IDS)
def test_plain_string_event_is_accepted(
    recorder: Recorder, name: str, send: Callable[[str, dict[str, Any]], None], room: str
) -> None:
    send("storm.alert", {})
    assert [(event, to) for event, _, to in recorder.sent] == [("storm.alert", room)]


def test_occurred_at_is_added_without_changing_the_callers_dict(recorder: Recorder) -> None:
    payload = {"trail_id": 42}
    before = datetime.now(UTC).replace(microsecond=0)

    emit_to_trail(42, "storm.alert", payload)

    assert payload == {"trail_id": 42}
    occurred_at = recorder.sent[0][1]["occurred_at"]
    assert occurred_at.endswith("Z")
    assert before <= datetime.fromisoformat(occurred_at) <= datetime.now(UTC)


def test_given_occurred_at_is_kept(recorder: Recorder) -> None:
    emit_to_admins("storm.alert", {"occurred_at": "2020-01-01T00:00:00Z"})
    assert recorder.sent[0][1] == {"occurred_at": "2020-01-01T00:00:00Z"}


def test_disconnect_user_sends_the_control_message(recorder: Recorder) -> None:
    disconnect_user(5)
    assert recorder.sent == [(DISCONNECT_CONTROL_EVENT, {}, "user:5")]
    assert DISCONNECT_CONTROL_EVENT not in SERVER_EVENTS


@pytest.mark.parametrize("bad_id", [0, -1, None, "42", True])
def test_disconnect_user_rejects_a_bad_id(recorder: Recorder, bad_id: Any) -> None:
    with pytest.raises(ValueError, match="user_id must be a positive integer"):
        disconnect_user(bad_id)
    assert recorder.sent == []


def test_send_failure_is_logged_without_values_and_not_raised(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail() -> Recorder:
        raise ConnectionError("redis://:secret-password@host marko@example.com")

    monkeypatch.setattr(emit, "_sender", fail)
    emit_to_admins("role_request.created", {"user": {"email": "marko@example.com"}, "request_id": 987654321})
    disconnect_user(5)

    assert [record.levelno for record in caplog.records] == [logging.ERROR, logging.ERROR]
    assert "role_request.created to admins: ConnectionError" in caplog.text
    for secret in ("marko@example.com", "987654321", "secret-password"):
        assert secret not in caplog.text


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
