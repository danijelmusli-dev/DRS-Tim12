"""Room names and the queue channel, shared by the server and the external emitter (docs/contracts/websocket-events.md)."""

SOCKETIO_CHANNEL = "socketio"
ADMINS_ROOM = "admins"


def user_room(user_id: int) -> str:
    return f"user:{user_id}"
