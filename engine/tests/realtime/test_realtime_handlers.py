"""Handshake and trail subscription handlers, without a server (websocket-events.md §3 and §4)."""

import subprocess
import sys
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from flask import Flask
from flask_socketio import ConnectionRefusedError
from redis.exceptions import RedisError
from sqlalchemy.exc import OperationalError

from app.auth.types import AuthenticatedUser, Role
from app.common.errors import ServiceUnavailable
from app.realtime import handlers, trails

SID = "sid-1"


class Socket:
    """The room membership of one socket, as Flask-SocketIO would track it."""

    def __init__(self) -> None:
        self.rooms: list[str] = [SID]
        self.existing_trails: set[int] = set(range(1, 100))
        self.role: Role = "hiker"
        self.verified: list[str] = []

    def join(self, room: str) -> None:
        if room not in self.rooms:
            self.rooms.append(room)

    def leave(self, room: str) -> None:
        if room in self.rooms:
            self.rooms.remove(room)

    def verify(self, token: str) -> AuthenticatedUser | None:
        self.verified.append(token)
        return AuthenticatedUser(id=7, role=self.role) if token == "good-token" else None


@pytest.fixture
def socket(monkeypatch: pytest.MonkeyPatch) -> Iterator[Socket]:
    fake = Socket()
    monkeypatch.setattr(handlers, "_current_sid", lambda: SID)
    monkeypatch.setattr(handlers, "join_room", fake.join)
    monkeypatch.setattr(handlers, "leave_room", fake.leave)
    monkeypatch.setattr(handlers, "rooms", lambda: list(fake.rooms))
    monkeypatch.setattr(handlers, "verify_socket_token", fake.verify)
    monkeypatch.setattr(handlers, "trail_exists", lambda trail_id: trail_id in fake.existing_trails)
    monkeypatch.setattr(handlers, "install_control_handler", lambda server: None)
    handlers._sessions.clear()
    yield fake
    handlers._sessions.clear()


def _raise(error: Exception) -> Any:
    def fail(*_: object) -> None:
        raise error

    return fail


def _tokens() -> dict[str, str]:
    return {sid: session.token for sid, session in handlers._sessions.items()}


def _trail_rooms(socket: Socket) -> list[str]:
    return [room for room in socket.rooms if room.startswith("trail:")]


@pytest.mark.parametrize(("role", "admins"), [("hiker", False), ("author", False), ("admin", True)])
def test_connect_joins_the_rooms_of_the_user(socket: Socket, role: Role, admins: bool) -> None:
    socket.role = role

    handlers.handle_connect({"token": "good-token"})

    assert "user:7" in socket.rooms
    assert ("admins" in socket.rooms) is admins
    assert _tokens() == {SID: "good-token"}


@pytest.mark.parametrize(
    "auth",
    [None, "good-token", ["good-token"], {}, {"token": None}, {"token": 5}, {"token": ""}, {"token": "bad"}],
)
def test_connect_is_refused_with_the_documented_data(socket: Socket, auth: Any) -> None:
    with pytest.raises(ConnectionRefusedError) as refused:
        handlers.handle_connect(auth)

    assert refused.value.error_args == {
        "message": "Authentication required.",
        "data": {"code": "UNAUTHORIZED", "message": "Authentication required."},
    }
    assert socket.rooms == [SID]
    assert _tokens() == {}


@pytest.mark.parametrize("error", [ServiceUnavailable(), RuntimeError("good-token is broken")])
def test_connect_fails_closed_without_logging_the_token(
    socket: Socket, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, error: Exception
) -> None:
    monkeypatch.setattr(handlers, "verify_socket_token", _raise(error))

    with pytest.raises(ConnectionRefusedError):
        handlers.handle_connect({"token": "good-token"})

    assert socket.rooms == [SID]
    assert "good-token" not in caplog.text


def test_connect_refuses_an_account_deleted_during_the_handshake(
    socket: Socket, monkeypatch: pytest.MonkeyPatch
) -> None:
    answers = [AuthenticatedUser(id=7, role="admin"), None]
    monkeypatch.setattr(handlers, "verify_socket_token", lambda token: answers.pop(0))

    with pytest.raises(ConnectionRefusedError):
        handlers.handle_connect({"token": "good-token"})

    assert "admins" not in socket.rooms
    assert _tokens() == {}


def test_disconnect_forgets_the_token(socket: Socket) -> None:
    handlers.handle_connect({"token": "good-token"})

    handlers.handle_disconnect("client disconnect")
    handlers.handle_disconnect()  # nothing left, still fine

    assert _tokens() == {}


@pytest.fixture
def connected(socket: Socket) -> Socket:
    handlers.handle_connect({"token": "good-token"})
    socket.verified.clear()
    return socket


def test_subscribe_joins_and_checks_the_token_every_time(connected: Socket) -> None:
    assert handlers.handle_trail_subscribe({"trail_id": 42}) == {"ok": True}
    assert handlers.handle_trail_subscribe({"trail_id": 42}) == {"ok": True}

    assert _trail_rooms(connected) == ["trail:42"]
    assert connected.verified == ["good-token", "good-token"]


BAD_PAYLOADS: list[Any] = [None, 42, "42", [], {}]
BAD_PAYLOADS += [{"trail_id": value} for value in (None, "42", 4.0, True, 0, -1)]


@pytest.mark.parametrize("data", BAD_PAYLOADS)
@pytest.mark.parametrize("handler", [handlers.handle_trail_subscribe, handlers.handle_trail_unsubscribe])
def test_bad_payload_is_a_validation_error(connected: Socket, handler: Any, data: Any) -> None:
    ack = handler(data)

    assert ack["ok"] is False
    assert ack["error"]["code"] == "VALIDATION_ERROR"
    assert _trail_rooms(connected) == []


@pytest.mark.parametrize("handler", [handlers.handle_trail_subscribe, handlers.handle_trail_unsubscribe])
def test_events_without_arguments_do_not_crash(connected: Socket, handler: Any) -> None:
    assert handler()["error"]["code"] == "VALIDATION_ERROR"


def test_subscribe_to_a_missing_trail(connected: Socket) -> None:
    ack = handlers.handle_trail_subscribe({"trail_id": 500})

    assert ack == {"ok": False, "error": {"code": "NOT_FOUND", "message": "Trail not found."}}
    assert _trail_rooms(connected) == []


@pytest.mark.parametrize("token", [None, "revoked"])
def test_subscribe_with_a_token_that_is_no_longer_valid(connected: Socket, token: str | None) -> None:
    if token is None:
        handlers._sessions.clear()
    else:
        handlers._sessions[SID].token = token

    ack = handlers.handle_trail_subscribe({"trail_id": 42})

    assert ack["error"]["code"] == "UNAUTHORIZED"
    assert _trail_rooms(connected) == []


def test_at_most_twenty_trail_rooms(connected: Socket) -> None:
    for trail_id in range(1, 21):
        assert handlers.handle_trail_subscribe({"trail_id": trail_id}) == {"ok": True}

    ack = handlers.handle_trail_subscribe({"trail_id": 21})

    assert ack["error"]["code"] == "VALIDATION_ERROR"
    assert len(_trail_rooms(connected)) == 20
    assert handlers.handle_trail_subscribe({"trail_id": 20}) == {"ok": True}  # already in: takes no new place
    assert handlers.handle_trail_unsubscribe({"trail_id": 1}) == {"ok": True}
    assert handlers.handle_trail_subscribe({"trail_id": 21}) == {"ok": True}


def test_limit_holds_for_concurrent_subscribes(connected: Socket, monkeypatch: pytest.MonkeyPatch) -> None:
    barrier = threading.Event()
    monkeypatch.setattr(handlers, "trail_exists", lambda trail_id: barrier.wait(5))
    acks: list[Any] = []
    threads = [
        threading.Thread(
            target=lambda number=number: acks.append(handlers.handle_trail_subscribe({"trail_id": number}))
        )
        for number in range(1, 31)
    ]
    for thread in threads:
        thread.start()
    barrier.set()
    for thread in threads:
        thread.join(5)

    assert len(_trail_rooms(connected)) == 20
    assert sum(ack["ok"] for ack in acks) == 20
    assert {ack["error"]["code"] for ack in acks if not ack["ok"]} == {"VALIDATION_ERROR"}


def test_unsubscribe_does_not_overtake_a_running_subscribe(connected: Socket, monkeypatch: pytest.MonkeyPatch) -> None:
    querying, answer = threading.Event(), threading.Event()

    def slow_trail_exists(trail_id: int) -> bool:
        querying.set()
        return answer.wait(5)

    monkeypatch.setattr(handlers, "trail_exists", slow_trail_exists)
    subscribe = threading.Thread(target=handlers.handle_trail_subscribe, args=({"trail_id": 42},))
    unsubscribe = threading.Thread(target=handlers.handle_trail_unsubscribe, args=({"trail_id": 42},))
    subscribe.start()
    assert querying.wait(5)
    unsubscribe.start()
    unsubscribe.join(0.2)
    assert unsubscribe.is_alive()  # waits its turn
    answer.set()
    subscribe.join(5)
    unsubscribe.join(5)

    assert _trail_rooms(connected) == []


def test_unexpected_error_is_acked_without_logging_the_token(
    app: Flask, connected: Socket, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(handlers, "verify_socket_token", _raise(RuntimeError("good-token is broken")))

    with app.app_context():
        ack = handlers.handle_trail_subscribe({"trail_id": 42})

    assert ack["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert "good-token" not in caplog.text


def test_unsubscribe_leaves_the_room_and_is_idempotent(connected: Socket) -> None:
    handlers.handle_trail_subscribe({"trail_id": 42})

    assert handlers.handle_trail_unsubscribe({"trail_id": 42}) == {"ok": True}
    assert handlers.handle_trail_unsubscribe({"trail_id": 42}) == {"ok": True}
    assert _trail_rooms(connected) == []


@pytest.mark.parametrize(
    ("target", "error"),
    [
        ("trail_exists", OperationalError("SELECT", {}, Exception("down"))),
        ("verify_socket_token", ServiceUnavailable()),
        ("verify_socket_token", RedisError("down")),
    ],
    ids=["database", "token-check", "redis"],
)
def test_subscribe_reports_an_unavailable_dependency(
    app: Flask, connected: Socket, monkeypatch: pytest.MonkeyPatch, target: str, error: Exception
) -> None:
    monkeypatch.setattr(handlers, target, _raise(error))

    with app.app_context():
        ack = handlers.handle_trail_subscribe({"trail_id": 42})

    assert ack["ok"] is False
    assert ack["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert _trail_rooms(connected) == []


def test_id_beyond_the_column_type_is_not_queried() -> None:
    assert trails.trail_exists(trails.MAX_TRAIL_ID + 1) is False


REGISTRATION_SCRIPT = """
from app.extensions import socketio
from app.factory import create_app

create_app(env={env!r})
print(",".join(sorted(socketio.server.handlers["/"])))
"""


def test_create_app_registers_the_handlers(unit_env: dict[str, str]) -> None:
    """In a fresh interpreter: this module imports the handlers itself, which would hide a missing import in the app."""
    result = subprocess.run(  # noqa: S603 (own interpreter, constant script)
        [sys.executable, "-c", REGISTRATION_SCRIPT.format(env=unit_env)],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "connect,disconnect,trail.subscribe,trail.unsubscribe"
