"""Emit helpers: the only way other modules send Socket.IO events (docs/contracts/module-interfaces.md, C3).

STUB (T-1.1): the functions validate their arguments and log, but send nothing yet.
"""

import logging

from app.notifications.types import JsonDict
from app.realtime.events import ADMINS_ROOM, SERVER_EVENTS, trail_room, user_room
from app.realtime.validation import ensure_json_object, ensure_positive_id

logger = logging.getLogger(__name__)


def _validate(event: str, payload: JsonDict) -> None:
    if not isinstance(event, str) or event not in SERVER_EVENTS:
        raise ValueError(f"Unknown Socket.IO event: {event!r}")
    ensure_json_object(payload)


def _emit(room: str, event: str, payload: JsonDict) -> None:
    _validate(event, payload)
    # STUB (T-1.1): replaced in T-1.2 when the Socket.IO server and the Redis message queue (REDIS_URL, C4) exist.
    # Only the payload keys are logged, never the values (they may hold personal data, CLAUDE.md §7).
    logger.info(
        "realtime stub: emit %s to %s (payload keys: %s)",
        event,
        room,
        ", ".join(sorted(map(str, payload))),
    )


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
