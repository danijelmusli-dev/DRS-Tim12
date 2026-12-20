"""RQ jobs used by the realtime integration test; a real worker imports them by name."""

from app.realtime.emit import emit_to_user


def emit_from_worker(user_id: int, trail_id: int) -> None:
    emit_to_user(user_id, "notification.created", {"trail_id": trail_id, "tag": "from-rq"})
