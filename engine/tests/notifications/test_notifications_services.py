"""Arguments of create_notification and notify_followers (module-interfaces.md, C3), without a database.

The SQL is replaced here; test_notifications_integration.py covers what is written.
"""

import inspect
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from rq.timeouts import JobTimeoutException
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError

from app.notifications import repository, services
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


class Session:
    def commit(self) -> None: ...

    def rollback(self) -> None: ...


@pytest.fixture(autouse=True)
def no_database(monkeypatch: pytest.MonkeyPatch) -> None:
    """Valid calls end at the SQL layer: nothing to insert, and the trail and log exist."""
    monkeypatch.setattr(services, "db", SimpleNamespace(session=Session()))
    monkeypatch.setattr(repository, "insert_one", lambda values: None)
    monkeypatch.setattr(repository, "insert_for_followers", lambda trail_id, **values: [])
    monkeypatch.setattr(repository, "trail_exists", lambda trail_id: True)
    monkeypatch.setattr(repository, "log_exists", lambda log_id: True)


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


def test_create_notification_returns_none_for_an_existing_key() -> None:
    assert _create(trail_id=42, log_id=311, payload={"trail_name": "Midžor"}) is None


def test_notify_followers_returns_zero_when_nothing_is_written() -> None:
    assert _notify(payload={"trail_name": "Midžor"}, exclude_user_id=8) == 0


@pytest.mark.parametrize("call", SERVICES, ids=SERVICE_IDS)
def test_message_and_payload_are_not_logged(call: Call, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        call(message="secret text", payload={"trail_name": "secret payload"})
    assert "secret" not in caplog.text


@pytest.mark.parametrize(
    "call",
    [
        lambda: _create(user_id=2**31),
        lambda: _create(trail_id=2**31),
        lambda: _create(log_id=2**31),
        lambda: _notify(trail_id=2**31),
        lambda: _notify(log_id=2**31),
    ],
    ids=["user", "trail", "log", "followers-trail", "followers-log"],
)
def test_id_beyond_the_column_type_is_a_lookup_error(call: Callable[[], Any]) -> None:
    with pytest.raises(LookupError):
        call()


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


@pytest.mark.parametrize("call", SERVICES, ids=SERVICE_IDS)
@pytest.mark.parametrize("payload", [{"a": "x\x00"}, {"a\x00": 1}, {"a": [{"b": "\x00"}]}])
def test_nul_in_payload_raises(call: Call, payload: Any) -> None:
    with pytest.raises(ValueError, match="payload must not contain NUL"):
        call(payload=payload)


@pytest.mark.parametrize("error_class", [OperationalError, IntegrityError])
def test_database_errors_do_not_print_the_parameters(
    monkeypatch: pytest.MonkeyPatch, error_class: type[DBAPIError]
) -> None:
    def fail(values: dict[str, Any]) -> None:
        raise error_class("INSERT", {"message": "secret text"}, Exception("down"))

    monkeypatch.setattr(repository, "insert_one", fail)

    with pytest.raises(error_class) as raised:
        _create()

    assert "secret text" not in str(raised.value)


def _row(user_id: int) -> SimpleNamespace:
    return SimpleNamespace(
        id=user_id, user_id=user_id, type="trail_log", trail_id=None, log_id=None, message="x", payload={},
        is_read=False, read_at=None, created_at=datetime(2026, 12, 10, tzinfo=UTC),
    )  # fmt: skip


@pytest.mark.parametrize(("answers", "reached"), [([True, True], [1, 2, 3]), ([True, False], [1, 2]), ([False], [1])])
def test_announcing_stops_when_redis_stops_answering(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, answers: list[bool], reached: list[int]
) -> None:
    sent: list[int] = []
    remaining = iter(answers)
    monkeypatch.setattr(repository, "insert_for_followers", lambda trail_id, **values: [_row(1), _row(2), _row(3)])
    monkeypatch.setattr(repository, "unread_counts", lambda user_ids: {})
    monkeypatch.setattr(services, "emit_to_user", lambda user_id, event, payload: sent.append(user_id))
    monkeypatch.setattr(services, "is_queue_reachable", lambda: next(remaining))

    assert _notify() == 3  # every row is stored, whoever was reached

    assert sent == reached
    skipped = 3 - len(reached)
    assert (f"{skipped} notifications are stored but not announced" in caplog.text) is (skipped > 0)


def test_job_timeout_while_announcing_is_not_swallowed(monkeypatch: pytest.MonkeyPatch) -> None:
    row = _row(8)

    def time_out(*_: object) -> None:
        raise JobTimeoutException

    monkeypatch.setattr(repository, "insert_one", lambda values: row)
    monkeypatch.setattr(repository, "unread_counts", lambda user_ids: {8: 1})
    monkeypatch.setattr(services, "emit_to_user", time_out)

    with pytest.raises(JobTimeoutException):
        _create()
