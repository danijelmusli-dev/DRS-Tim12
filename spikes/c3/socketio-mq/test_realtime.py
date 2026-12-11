"""End-to-end tests against the running spike stack (`./stack.sh up`).

The emit always comes from a *separate OS process* (`emitter.py`), so a pass proves the Redis message queue path,
not an in-process emit.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest
import redis
import requests
import socketio

from auth_stub import blacklist_key

SERVER_URL = os.environ.get("SPIKE_SERVER_URL", "http://localhost:8055")
REDIS_URL = os.environ.get("SPIKE_REDIS_URL", "redis://localhost:6390/0")
EVENT = "notification.created"
DELIVERY_TIMEOUT_S = 5.0
SILENCE_WINDOW_S = 2.0
HERE = Path(__file__).resolve().parent


class Listener:
    """A WebSocket-only Socket.IO client that records ``notification.created`` events."""

    def __init__(self, token: str, transports: list[str] | None = None):
        self.client = socketio.Client(reconnection=False)
        self.events: list[dict] = []
        self.received = threading.Event()
        self.client.on(EVENT, self._on_event)
        self.client.connect(
            SERVER_URL, auth={"token": token}, transports=transports or ["websocket"], wait_timeout=DELIVERY_TIMEOUT_S
        )

    def _on_event(self, payload: dict) -> None:
        self.events.append(payload)
        self.received.set()

    def close(self) -> None:
        if self.client.connected:
            self.client.disconnect()


def emit_from_other_process(*args: str) -> None:
    result = subprocess.run(
        [sys.executable, str(HERE / "emitter.py"), "--redis", REDIS_URL, *args],
        cwd=HERE,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr


@pytest.fixture(scope="session", autouse=True)
def stack_is_running():
    try:
        response = requests.get(f"{SERVER_URL}/health", timeout=3)
        response.raise_for_status()
    except requests.RequestException as exc:
        pytest.fail(f"Spike stack is not running at {SERVER_URL} ({exc}). Start it with ./stack.sh up", pytrace=False)


@pytest.fixture
def redis_client():
    client = redis.Redis.from_url(REDIS_URL)
    yield client
    client.close()


@pytest.fixture
def listeners():
    opened: list[Listener] = []

    def open_listener(token: str, transports: list[str] | None = None) -> Listener:
        listener = Listener(token, transports)
        opened.append(listener)
        return listener

    yield open_listener
    for listener in opened:
        listener.close()


def test_event_reaches_only_target_user(listeners):
    alice = listeners("alice-token")
    bob = listeners("bob-token")

    emit_from_other_process("--user", "1", "--message", "for Alice only")

    assert alice.received.wait(DELIVERY_TIMEOUT_S), "Alice did not get her event"
    assert alice.events[0]["notification"]["message"] == "for Alice only"
    assert alice.events[0]["target_user_id"] == 1
    assert not bob.received.wait(SILENCE_WINDOW_S), f"Bob got Alice's event: {bob.events}"


def test_other_direction_reaches_only_bob(listeners):
    alice = listeners("alice-token")
    bob = listeners("bob-token")

    emit_from_other_process("--user", "2", "--message", "for Bob only")

    assert bob.received.wait(DELIVERY_TIMEOUT_S)
    assert not alice.received.wait(SILENCE_WINDOW_S), f"Alice got Bob's event: {alice.events}"


def test_all_tabs_of_same_user_get_the_event(listeners):
    tab1 = listeners("alice-token")
    tab2 = listeners("alice-token")

    emit_from_other_process("--user", "1")

    assert tab1.received.wait(DELIVERY_TIMEOUT_S)
    assert tab2.received.wait(DELIVERY_TIMEOUT_S)


def test_admins_room_only_for_admin_role(listeners):
    admin = listeners("admin-token")
    author = listeners("carol-token")

    emit_from_other_process("--admins", "--message", "new author request")

    assert admin.received.wait(DELIVERY_TIMEOUT_S)
    assert not author.received.wait(SILENCE_WINDOW_S)


def test_unknown_token_is_refused(listeners):
    with pytest.raises(socketio.exceptions.ConnectionError):
        listeners("forged-token")


def test_missing_token_is_refused():
    client = socketio.Client(reconnection=False)
    with pytest.raises(socketio.exceptions.ConnectionError):
        client.connect(SERVER_URL, transports=["websocket"], wait_timeout=DELIVERY_TIMEOUT_S)


def test_blacklisted_token_is_refused(listeners, redis_client):
    key = blacklist_key("jti-bob")
    redis_client.set(key, 1, ex=60)
    try:
        with pytest.raises(socketio.exceptions.ConnectionError):
            listeners("bob-token")
    finally:
        redis_client.delete(key)
    # Once the key is gone the same token works again.
    assert listeners("bob-token").client.connected


def test_long_polling_transport_is_refused(listeners):
    with pytest.raises(socketio.exceptions.ConnectionError):
        listeners("alice-token", transports=["polling"])
