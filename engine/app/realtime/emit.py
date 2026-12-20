"""Emit helpers: the only way other modules send Socket.IO events (docs/contracts/module-interfaces.md, C3).

The web process sends through the app's ``socketio``. Every other process (RQ worker, storm worker) publishes through a
queue-only instance, and the web server delivers the message to its clients (websocket-events.md §2).
"""

import functools
import logging
import os
from datetime import UTC, datetime
from typing import Final
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from flask import current_app, has_app_context
from flask_socketio import SocketIO
from redis.exceptions import RedisError

from app.extensions import socketio
from app.infra.redis import SOCKET_TIMEOUT_S, get_redis
from app.notifications.types import JsonDict
from app.realtime.control import DISCONNECT_CONTROL_EVENT
from app.realtime.events import ADMINS_ROOM, SERVER_EVENTS, SOCKETIO_CHANNEL, trail_room, user_room
from app.realtime.validation import ensure_json_object, ensure_positive_id

logger = logging.getLogger(__name__)

OCCURRED_AT_KEY: Final = "occurred_at"


def _validate(event: str, payload: JsonDict) -> None:
    if not isinstance(event, str) or event not in SERVER_EVENTS:
        raise ValueError(f"Unknown Socket.IO event: {event!r}")
    ensure_json_object(payload)


def _with_occurred_at(payload: JsonDict) -> JsonDict:
    """A copy with ``occurred_at`` added when missing; the caller's dict is not changed."""
    if OCCURRED_AT_KEY in payload:
        return dict(payload)
    now = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    return {**payload, OCCURRED_AT_KEY: now}


def _with_short_timeouts(redis_url: str) -> str:
    """Bound how long a publish can block when Redis is unreachable. Values already in the URL win."""
    parts = urlsplit(redis_url)
    timeouts = {"socket_timeout": str(SOCKET_TIMEOUT_S), "socket_connect_timeout": str(SOCKET_TIMEOUT_S)}
    query = {**timeouts, **dict(parse_qsl(parts.query))}
    return urlunsplit(parts._replace(query=urlencode(query)))


@functools.cache
def _queue_only_socketio(redis_url: str) -> SocketIO:
    """One publisher per process (and Redis URL). It has no Flask app and serves no clients."""
    return SocketIO(message_queue=_with_short_timeouts(redis_url), channel=SOCKETIO_CHANNEL, async_mode="threading")


def _redis_url() -> str:
    if has_app_context():
        return str(current_app.config["REDIS_URL"])
    url = os.environ.get("REDIS_URL", "").strip()
    if not url:
        raise RuntimeError("REDIS_URL is not set")
    return url


def _sender() -> SocketIO:
    # ``create_app`` alone does not make a web process (a worker may call it too). python-socketio sets
    # ``manager_initialized`` when the first client connects, which only happens in the web process. Before that there
    # is nobody to deliver to locally, so publishing through the queue is just as good.
    server = socketio.server
    if server is not None and server.manager_initialized:
        return socketio
    return _queue_only_socketio(_redis_url())


def _send(room: str, event: str, payload: JsonDict) -> None:
    """Send and never raise: the caller's work is already committed.

    python-socketio itself logs an unreachable Redis at ERROR level without raising; this catches everything else.
    """
    try:
        _sender().emit(event, payload, to=room)
    except Exception as error:  # fire-and-forget by contract
        # Only the type: an exception message could quote payload values or the Redis URL with its password.
        logger.error("Could not send %s to %s: %s", event, room, type(error).__name__)  # noqa: TRY400 (no traceback)


def _emit(room: str, event: str, payload: JsonDict) -> None:
    _validate(event, payload)
    _send(room, event, _with_occurred_at(payload))


def is_queue_reachable() -> bool:
    """Whether the Redis message queue answers right now. Needs the app (``create_app``).

    ``emit_*`` never reports a failure, and each call can block for seconds while Redis is down. A caller that sends
    many events checks this between them and stops early.
    """
    try:
        get_redis().ping()
    except RedisError:
        return False
    return True


def emit_to_user(user_id: int, event: str, payload: JsonDict) -> None:
    """Emit a Socket.IO event to every open socket of one user (room ``user:{user_id}``).

    Args:
        user_id: target user id.
        event: event name from ``docs/contracts/websocket-events.md`` (e.g. "role_request.reviewed").
        payload: JSON-serialisable dict exactly as documented for that event. ``occurred_at`` is added if missing.

    Returns:
        None. Fire-and-forget: delivery is at most once, offline users get nothing (use notifications for durability).

    Raises:
        ValueError: unknown event name or non-JSON-serialisable payload (programming error, raised before sending).
            This implementation also raises it for a non-positive ``user_id`` / ``trail_id`` (an invalid room).
        Never raises for Redis / Socket.IO failures: they are logged at ERROR level and swallowed, so a failed emit can
        never roll back or fail the caller's already committed work.

    Idempotency: not idempotent; every call sends one event. Call it only after the DB transaction has committed.
    """
    ensure_positive_id(user_id, name="user_id")
    _emit(user_room(user_id), event, payload)


def emit_to_admins(event: str, payload: JsonDict) -> None:
    """Emit to room ``admins`` (every socket whose user had role admin at connect). Same rules as ``emit_to_user``."""
    _emit(ADMINS_ROOM, event, payload)


def emit_to_trail(trail_id: int, event: str, payload: JsonDict) -> None:
    """Emit to room ``trail:{trail_id}`` (sockets that have the trail page open). Same rules as ``emit_to_user``."""
    ensure_positive_id(trail_id, name="trail_id")
    _emit(trail_room(trail_id), event, payload)


def disconnect_user(user_id: int) -> None:
    """Close every open socket of one user, from any process (C1 calls it after deleting an account).

    Raises:
        ValueError: ``user_id`` is not a positive integer.
        Never raises for Redis / Socket.IO failures (logged at ERROR level).

    Idempotency: yes; a user with no open socket is a no-op.
    """
    ensure_positive_id(user_id, name="user_id")
    _send(user_room(user_id), DISCONNECT_CONTROL_EVENT, {})
