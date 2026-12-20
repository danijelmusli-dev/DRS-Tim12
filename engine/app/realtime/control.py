"""Server-side control messages that travel over the Socket.IO message queue.

``disconnect_user`` can be called in any process, but only the web process knows that user's sockets, and the queue can
only address a single socket id for a disconnect. So the request travels as an emit to the user's room with a reserved
event name, which the web server intercepts and turns into disconnects instead of delivering it.

The interception wraps ``PubSubManager._handle_emit`` (private API of the pinned python-socketio); the integration test
of ``disconnect_user`` covers it.
"""

from typing import Any, Final

# Not a ServerEvent: emit_* cannot send it, and clients cannot publish to the queue.
DISCONNECT_CONTROL_EVENT: Final = "_server.disconnect"

_INSTALLED_MARKER: Final = "_drs_control_installed"


def install_control_handler(server: Any) -> None:
    """Make this web server obey control messages. Safe to call on every connect."""
    manager = server.manager
    if getattr(manager, _INSTALLED_MARKER, False):
        return
    deliver = manager._handle_emit

    def handle_emit(message: dict[str, Any]) -> None:
        if message.get("event") != DISCONNECT_CONTROL_EVENT:
            deliver(message)
            return
        namespace = message.get("namespace") or "/"
        # Copied first: disconnecting changes the room while it is being walked.
        for sid, _ in list(manager.get_participants(namespace, message.get("room"))):
            server.disconnect(sid, namespace=namespace, ignore_queue=True)

    manager._handle_emit = handle_emit
    setattr(manager, _INSTALLED_MARKER, True)
