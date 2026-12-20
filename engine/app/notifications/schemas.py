"""The notification object and the list query (api/notifications.md).

The same object is returned by the API and sent in the ``notification.created`` event (websocket-events.md §5.4).
``event_key`` is internal and has no field here, so it can never be returned.
"""

from datetime import UTC, datetime
from typing import Any, Final, cast

from marshmallow import EXCLUDE, Schema, fields, validate

from app.realtime.events import NotificationObject

TIMESTAMP_FORMAT: Final = "%Y-%m-%dT%H:%M:%SZ"


class UtcTimestamp(fields.Field[datetime]):
    """An aware ``datetime`` as ISO 8601 UTC with ``Z`` (conventions §1)."""

    def _serialize(self, value: datetime | None, attr: str | None, obj: Any, **kwargs: Any) -> str | None:
        return None if value is None else value.astimezone(UTC).strftime(TIMESTAMP_FORMAT)


class NotificationSchema(Schema):
    id = fields.Integer()
    type = fields.String()
    trail_id = fields.Integer(allow_none=True)
    log_id = fields.Integer(allow_none=True)
    message = fields.String()
    payload = fields.Dict()
    is_read = fields.Boolean()
    read_at = UtcTimestamp(allow_none=True)
    created_at = UtcTimestamp()


class ListQuerySchema(Schema):
    """``unread_only`` of the list; ``page`` and ``per_page`` are read by the shared pagination helper."""

    class Meta:
        unknown = EXCLUDE

    unread_only = fields.String(load_default="false", validate=validate.OneOf(("true", "false")))


_notification_schema = NotificationSchema()


def serialize_notification(notification: object) -> NotificationObject:
    """The public object of a ``Notification`` (or a result row with the same columns)."""
    return cast(NotificationObject, _notification_schema.dump(notification))
