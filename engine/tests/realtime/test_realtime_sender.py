"""Which Socket.IO instance sends, and what happens when Redis is down (websocket-events.md §2)."""

import logging
import time
from collections.abc import Iterator
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
from flask import Flask

from app.extensions import socketio
from app.infra.redis import SOCKET_TIMEOUT_S
from app.realtime import emit

PUBLISH_ATTEMPTS = 2  # python-socketio tries a publish twice
TIMING_MARGIN_S = 2


@pytest.fixture(autouse=True)
def fresh_publishers() -> Iterator[None]:
    emit._queue_only_socketio.cache_clear()
    yield
    emit._queue_only_socketio.cache_clear()


def test_app_without_clients_publishes_through_a_queue_only_instance(app: Flask) -> None:
    # A worker that called create_app() has a server, but no client ever connected to it.
    assert socketio.server is not None

    with app.app_context():
        sender = emit._sender()

    assert sender is not socketio
    assert sender.server.manager.write_only is True
    assert sender.server.manager.channel == "socketio"


@pytest.mark.usefixtures("app")
def test_web_server_with_clients_uses_the_app_instance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socketio, "server", SimpleNamespace(manager_initialized=True))

    assert emit._sender() is socketio


def test_without_an_app_the_url_comes_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socketio, "server", None)
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:1/3")

    sender = emit._sender()

    assert sender.server.manager.redis_url.startswith("redis://127.0.0.1:1/3?")
    assert emit._sender() is sender  # one per process


def test_missing_redis_url_is_logged_not_raised(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(socketio, "server", None)
    monkeypatch.delenv("REDIS_URL", raising=False)

    emit.emit_to_admins("storm.alert", {})

    assert "Could not send storm.alert to admins: RuntimeError" in caplog.text


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("redis://h:6379/0", {"socket_timeout": ["2.0"], "socket_connect_timeout": ["2.0"]}),
        ("redis://h:6379/0?socket_timeout=9", {"socket_timeout": ["9"], "socket_connect_timeout": ["2.0"]}),
    ],
)
def test_publisher_url_gets_short_timeouts(url: str, expected: dict[str, list[str]]) -> None:
    assert parse_qs(urlsplit(emit._with_short_timeouts(url)).query) == expected


def test_unreachable_redis_is_logged_as_error_and_returns_quickly(app: Flask, caplog: pytest.LogCaptureFixture) -> None:
    calls = 2
    # Linux refuses the connection at once; Windows needs about SOCKET_TIMEOUT_S for every attempt.
    longest_s = calls * PUBLISH_ATTEMPTS * SOCKET_TIMEOUT_S + TIMING_MARGIN_S
    started = time.monotonic()

    with app.app_context():
        emit.emit_to_user(5, "notification.created", {"secret_value": "do-not-log-me"})
        emit.disconnect_user(5)

    assert time.monotonic() - started < longest_s
    errors = [record for record in caplog.records if record.levelno == logging.ERROR]
    assert any("Cannot publish to redis" in record.getMessage() for record in errors)
    assert "do-not-log-me" not in caplog.text


def test_queue_is_not_reachable_without_redis(app: Flask) -> None:
    with app.app_context():
        assert emit.is_queue_reachable() is False


@pytest.mark.integration
@pytest.mark.usefixtures("integration_app")
def test_queue_is_reachable_with_redis() -> None:
    assert emit.is_queue_reachable() is True
