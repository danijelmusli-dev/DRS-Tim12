"""The notification sent to the followers of a trail when somebody logs a traversal (REQ-34).

The text is final (the client shows it as it is) and is built in one place. It is in Serbian, like the rest of the user
interface, and does not assume anybody's gender.
"""

from typing import Final

from app.activity.types import LogEntry
from app.notifications.services import MAX_MESSAGE_LENGTH
from app.notifications.types import TrailLogNotificationPayload

ELLIPSIS: Final = "…"
MINUTES_PER_HOUR: Final = 60
_MESSAGE: Final = "Novi prelazak staze „{trail}“: {person}, {duration}."


def format_duration(duration_min: int) -> str:
    """``245`` -> ``4 h 5 min``; whole hours and short times drop the zero part (``2 h``, ``45 min``)."""
    hours, minutes = divmod(duration_min, MINUTES_PER_HOUR)
    parts = ([f"{hours} h"] if hours else []) + ([f"{minutes} min"] if minutes or not hours else [])
    return " ".join(parts)


def _shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: max(limit - len(ELLIPSIS), 0)] + ELLIPSIS


def trail_log_message(entry: LogEntry) -> str:
    """The text of the notification. Never longer than the column allows, whatever the names are."""
    person = f"{entry.user_first_name} {entry.user_last_name}"
    duration = format_duration(entry.duration_min)
    fixed = len(_MESSAGE.format(trail="", person=person, duration=duration))
    return _MESSAGE.format(
        trail=_shorten(entry.trail_name, MAX_MESSAGE_LENGTH - fixed), person=person, duration=duration
    )


def trail_log_payload(entry: LogEntry) -> TrailLogNotificationPayload:
    """``payload`` of the ``trail_log`` notification (api/notifications.md)."""
    return {
        "trail_name": entry.trail_name,
        "log_id": entry.id,
        "logged_by": {"id": entry.user_id, "first_name": entry.user_first_name, "last_name": entry.user_last_name},
        "duration_min": entry.duration_min,
    }


def trail_log_event_key(log_id: int) -> str:
    """Idempotency key of the notification (module-interfaces.md, "Event keys")."""
    return f"trail_log:{log_id}"
