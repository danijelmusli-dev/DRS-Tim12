"""Socket.IO server handlers: handshake and trail rooms (docs/contracts/websocket-events.md §3 and §4).

Importing this module registers the handlers on ``app.extensions.socketio``. The server alone assigns ``user:{id}`` and
``admins``; the only rooms a client can ask for are ``trail:{id}``.
"""

import logging
import threading
from dataclasses import dataclass, field
from typing import Any, Final, cast

from flask import request
from flask_socketio import ConnectionRefusedError, join_room, leave_room, rooms

from app.auth.services import verify_socket_token
from app.auth.types import AuthenticatedUser
from app.common.errors import ServiceUnavailable
from app.extensions import db, socketio
from app.realtime.control import install_control_handler
from app.realtime.events import (
    ADMINS_ROOM,
    MAX_TRAIL_ROOMS_PER_SOCKET,
    TRAIL_ROOM_PREFIX,
    ClientEvent,
    SubscribeAck,
    SubscribeErrorCode,
    trail_room,
    user_room,
)
from app.realtime.trails import trail_exists
from app.realtime.validation import ensure_positive_id

logger = logging.getLogger(__name__)

UNAUTHORIZED_MESSAGE: Final = "Authentication required."
INVALID_TRAIL_ID_MESSAGE: Final = "trail_id must be a positive integer."
ROOM_LIMIT_MESSAGE: Final = f"At most {MAX_TRAIL_ROOMS_PER_SOCKET} trails can be followed live at once."
NOT_FOUND_MESSAGE: Final = "Trail not found."
UNAVAILABLE_MESSAGE: Final = "The service is temporarily unavailable. Try again later."


@dataclass(slots=True)
class _SocketSession:
    # Kept so every subscribe can check the token again. Never logged.
    token: str = field(repr=False)
    # Events of one socket are handled concurrently. Holding this makes subscribe and unsubscribe run in the order
    # they arrived, keeps the room limit exact and allows one database query per socket at a time.
    lock: threading.Lock = field(default_factory=threading.Lock)


# sid -> session, only in this process's memory.
_sessions: dict[str, _SocketSession] = {}


def _current_sid() -> str:
    return str(cast(Any, request).sid)  # set by Flask-SocketIO; unknown to Flask's type


def _trail_room_count() -> int:
    return sum(room.startswith(TRAIL_ROOM_PREFIX) for room in rooms())


def _refused() -> ConnectionRefusedError:
    # Two arguments, so the client gets the dict as ``data`` of ``connect_error``.
    return ConnectionRefusedError(UNAUTHORIZED_MESSAGE, {"code": "UNAUTHORIZED", "message": UNAUTHORIZED_MESSAGE})


def _authenticate_handshake(token: str) -> AuthenticatedUser | None:
    """``None`` for every failure: the handshake is fail-closed and never tells the client why."""
    try:
        return verify_socket_token(token)
    except ServiceUnavailable:
        logger.warning("Socket refused: the token cannot be checked right now")
    except Exception as error:  # fail closed on anything unexpected
        logger.error("Socket refused: token check failed with %s", type(error).__name__)  # noqa: TRY400
    return None


def handle_connect(auth: Any = None) -> None:
    token = auth.get("token") if isinstance(auth, dict) else None
    if not isinstance(token, str) or not token:
        raise _refused()
    user = _authenticate_handshake(token)
    if user is None:
        raise _refused()
    install_control_handler(socketio.server)
    join_room(user_room(user.id))
    # Checked again now that disconnect_user can reach this socket: the account may have been deleted meanwhile.
    user = _authenticate_handshake(token)
    if user is None:
        raise _refused()
    if user.role == "admin":
        join_room(ADMINS_ROOM)
    _sessions[_current_sid()] = _SocketSession(token)


def handle_disconnect(*_: object) -> None:
    _sessions.pop(_current_sid(), None)


def _ok() -> SubscribeAck:
    return {"ok": True}


def _error(code: SubscribeErrorCode, message: str) -> SubscribeAck:
    return {"ok": False, "error": {"code": code, "message": message}}


def _trail_id(data: Any) -> int | None:
    value = data.get("trail_id") if isinstance(data, dict) else None
    try:
        ensure_positive_id(value, name="trail_id")
    except ValueError:
        return None
    return cast(int, value)


def _subscribe(token: str, data: Any) -> SubscribeAck:
    """Check the token, the payload, the room limit and the trail, in that order, then join."""
    if verify_socket_token(token) is None:
        return _error("UNAUTHORIZED", UNAUTHORIZED_MESSAGE)
    trail_id = _trail_id(data)
    if trail_id is None:
        return _error("VALIDATION_ERROR", INVALID_TRAIL_ID_MESSAGE)
    room = trail_room(trail_id)
    if room in rooms():
        return _ok()
    if _trail_room_count() >= MAX_TRAIL_ROOMS_PER_SOCKET:
        return _error("VALIDATION_ERROR", ROOM_LIMIT_MESSAGE)
    if not trail_exists(trail_id):
        return _error("NOT_FOUND", NOT_FOUND_MESSAGE)
    join_room(room)
    return _ok()


def handle_trail_subscribe(data: Any = None, *_: object) -> SubscribeAck:
    session = _sessions.get(_current_sid())
    if session is None:
        return _error("UNAUTHORIZED", UNAUTHORIZED_MESSAGE)
    with session.lock:
        try:
            return _subscribe(session.token, data)
        except Exception as error:  # always ack, and never let a traceback that may quote the token reach the log
            db.session.rollback()
            logger.error("trail.subscribe failed: %s", type(error).__name__)  # noqa: TRY400 (no traceback)
            return _error("SERVICE_UNAVAILABLE", UNAVAILABLE_MESSAGE)


def handle_trail_unsubscribe(data: Any = None, *_: object) -> SubscribeAck:
    trail_id = _trail_id(data)
    if trail_id is None:
        return _error("VALIDATION_ERROR", INVALID_TRAIL_ID_MESSAGE)
    session = _sessions.get(_current_sid())
    if session is not None:  # without a session the socket is in no room
        with session.lock:  # after a subscribe that is still running, so it cannot join afterwards
            leave_room(trail_room(trail_id))
    return _ok()


# Registered without decorators, which would hide the handlers' types (flask_socketio ships none).
socketio.on_event("connect", handle_connect)
socketio.on_event("disconnect", handle_disconnect)
socketio.on_event(ClientEvent.TRAIL_SUBSCRIBE.value, handle_trail_subscribe)
socketio.on_event(ClientEvent.TRAIL_UNSUBSCRIBE.value, handle_trail_unsubscribe)
