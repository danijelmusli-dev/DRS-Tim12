"""A separate process (like the RQ worker or the storm worker) that emits through the Redis message queue.

It creates its own queue-only SocketIO instance (no Flask app), as in the Flask-SocketIO docs,
"Emitting from an External Process". Not monkey-patched (it is not a gevent process).

    python emitter.py --redis redis://localhost:6390/0 --user 1 --message "Hello"
    python emitter.py --redis redis://localhost:6390/0 --admins --message "New author request"
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime

from flask_socketio import SocketIO

from rooms import ADMINS_ROOM, SOCKETIO_CHANNEL, user_room

EVENT = "notification.created"


def build_payload(message: str, user_id: int | None) -> dict:
    now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    return {
        "notification": {"id": 0, "type": "trail_log", "message": message, "is_read": False, "created_at": now},
        "target_user_id": user_id,
        "occurred_at": now,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--redis", required=True)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--user", type=int)
    target.add_argument("--admins", action="store_true")
    parser.add_argument("--message", default="Hello from a separate process")
    args = parser.parse_args()

    socketio = SocketIO(message_queue=args.redis, channel=SOCKETIO_CHANNEL)
    room = ADMINS_ROOM if args.admins else user_room(args.user)
    socketio.emit(EVENT, build_payload(args.message, args.user), to=room)
    print(f"emitted {EVENT} to {room}")


if __name__ == "__main__":
    main()
