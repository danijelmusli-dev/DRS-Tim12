"""Input schemas for traversal logs (docs/contracts/api/activity.md, "Log input"; REQ-28, REQ-29, REQ-69).

The API takes hours + minutes and the schemas return minutes as ``duration_min`` (the stored column). Input arrives as
JSON or ``multipart/form-data``, so integers, decimals and booleans are also accepted as plain ASCII strings
("2", "14.25", "true"). The optional image is only accepted as an uploaded file object here; its type and size are
checked by C1's ``upload_image``.
"""

import math
import re
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, Final, TypedDict

from marshmallow import Schema, ValidationError, fields, post_load, validate, validates, validates_schema

from app.activity.types import FollowedEntry, FollowState, LogEntry, WeatherCondition
from app.realtime.events import TrailLogCreatedPayload, TrailLogEventLog

MAX_DURATION_HOURS: Final = 168
MAX_DURATION_MINUTES_FIELD: Final = 59
MIN_TOTAL_DURATION_MIN: Final = 1
MAX_TOTAL_DURATION_MIN: Final = 10080  # 7 days, ck_trail_logs_duration_min
MAX_DISTANCE_KM: Final = Decimal(1000)
DISTANCE_STEP: Final = Decimal("0.01")  # at most 2 decimals, NUMERIC(6,2)
MAX_DATABASE_ID: Final = 2**31 - 1  # ids are 32-bit INTEGER columns; a larger number is "not found"
TIMESTAMP_FORMAT: Final = "%Y-%m-%dT%H:%M:%SZ"
FUTURE_DATE_TOLERANCE: Final = timedelta(days=1)  # UTC + 1 day for users in other time zones

# ASCII only (``\d`` would also accept Arabic-Indic or full-width digits); short enough that int() can never overflow.
_WHOLE_NUMBER = re.compile(r"[0-9]{1,6}")
# Plain decimal notation: no sign, exponent, underscores or whitespace. Range and precision are checked afterwards.
_DECIMAL_NUMBER = re.compile(r"[0-9]{1,6}(\.[0-9]{1,6})?")


def utc_today() -> date:
    return datetime.now(UTC).date()


class WholeNumber(fields.Field[int]):
    """A non-negative integer given as an ``int`` or a short ASCII digit string (form data). Rejects bools, fractions."""

    default_error_messages = {"invalid": "Not a valid integer."}  # noqa: RUF012 (marshmallow API)

    def _deserialize(self, value: Any, attr: str | None, data: Mapping[str, Any] | None, **kwargs: Any) -> int:
        if isinstance(value, int) and not isinstance(value, bool):
            return value
        if isinstance(value, str) and _WHOLE_NUMBER.fullmatch(value):
            return int(value)
        raise self.make_error("invalid")


class DistanceKm(fields.Field[Decimal]):
    """A distance as JSON number or plain decimal string, returned as ``Decimal`` with exactly 2 places."""

    default_error_messages = {  # noqa: RUF012 (marshmallow API)
        "invalid": "Not a valid number.",
        "range": f"Must be greater than 0 and at most {MAX_DISTANCE_KM}.",
        "places": "Must have at most 2 decimal places.",
    }

    def _to_decimal(self, value: Any) -> Decimal:
        if isinstance(value, int) and not isinstance(value, bool):
            return Decimal(value)
        if isinstance(value, float) and math.isfinite(value):
            return Decimal(str(value))  # str() gives the shortest repr, so 14.2 stays 14.2
        if isinstance(value, str) and _DECIMAL_NUMBER.fullmatch(value):
            return Decimal(value)
        raise self.make_error("invalid")

    def _deserialize(self, value: Any, attr: str | None, data: Mapping[str, Any] | None, **kwargs: Any) -> Decimal:
        number = self._to_decimal(value)
        if number <= 0 or number > MAX_DISTANCE_KM:
            raise self.make_error("range")
        rounded = number.quantize(DISTANCE_STEP)
        if rounded != number:
            raise self.make_error("places")
        return rounded


class UploadedFile(fields.Field[Any]):
    """An uploaded file object (werkzeug ``FileStorage`` in the request), recognised by its ``filename``.

    An empty file part (``filename == ""``, what browsers send for an empty file input) means "no image" and loads as
    ``None``; the schema then drops it. Strings (an empty text field ``image=`` too) and other JSON values are
    rejected: images come only as multipart.
    """

    default_error_messages = {"invalid": "Not a valid file."}  # noqa: RUF012 (marshmallow API)

    def _deserialize(self, value: Any, attr: str | None, data: Mapping[str, Any] | None, **kwargs: Any) -> Any:
        filename = getattr(value, "filename", None)
        if isinstance(value, str) or not isinstance(filename, str):
            raise self.make_error("invalid")
        return value if filename else None


class _LogInputSchema(Schema):
    traversed_on = fields.Date(required=True)
    duration_hours = WholeNumber(required=True, load_only=True, validate=validate.Range(min=0, max=MAX_DURATION_HOURS))
    duration_minutes = WholeNumber(
        required=True,
        load_only=True,
        validate=validate.Range(min=0, max=MAX_DURATION_MINUTES_FIELD),
    )
    distance_km = DistanceKm(required=True)
    weather_condition = fields.Enum(WeatherCondition, by_value=True, required=True)
    image = UploadedFile(load_only=True)  # stored by C1's upload_image (decision O3)

    def __init__(self, *, today: Callable[[], date] = utc_today, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._today = today

    @validates("traversed_on")
    def _validate_traversed_on(self, value: date, **kwargs: Any) -> None:
        if value > self._today() + FUTURE_DATE_TOLERANCE:
            raise ValidationError("Traversal date cannot be in the future.")

    @validates_schema
    def _validate_duration(self, data: dict[str, Any], **kwargs: Any) -> None:
        has_hours = "duration_hours" in data
        has_minutes = "duration_minutes" in data
        if has_hours != has_minutes:
            missing = "duration_minutes" if has_hours else "duration_hours"
            raise ValidationError("duration_hours and duration_minutes are sent together.", field_name=missing)
        if has_hours:
            total = data["duration_hours"] * 60 + data["duration_minutes"]
            if not MIN_TOTAL_DURATION_MIN <= total <= MAX_TOTAL_DURATION_MIN:
                raise ValidationError(
                    f"Total duration must be between {MIN_TOTAL_DURATION_MIN} and {MAX_TOTAL_DURATION_MIN} minutes.",
                    field_name="duration_minutes",
                )

    @post_load
    def _normalise(self, data: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
        if "duration_hours" in data:
            data["duration_min"] = data.pop("duration_hours") * 60 + data.pop("duration_minutes")
        if "image" in data and data["image"] is None:
            del data["image"]
        return data


class LogCreateSchema(_LogInputSchema):
    """``POST /api/trails/{trail_id}/logs``: every field except ``image`` is required."""


class LogUpdateSchema(_LogInputSchema):
    """``PATCH /api/logs/{log_id}``: any subset of the fields, plus ``remove_image``.

    Always loads as partial (a ``partial`` argument to the constructor or to ``load`` is overridden).
    A new image together with ``remove_image=true`` is rejected (contradictory request).
    """

    remove_image = fields.Boolean(load_only=True)

    def __init__(self, *, today: Callable[[], date] = utc_today, **kwargs: Any) -> None:
        kwargs["partial"] = True
        super().__init__(today=today, **kwargs)

    def load(self, data: Any, **kwargs: Any) -> Any:
        kwargs["partial"] = True
        return super().load(data, **kwargs)

    @validates_schema
    def _validate_image_change(self, data: dict[str, Any], **kwargs: Any) -> None:
        if data.get("remove_image") and data.get("image") is not None:
            raise ValidationError("Send either a new image or remove_image, not both.", field_name="remove_image")


# --- Output ---------------------------------------------------------------------------------------------------------


class _TrailRef(TypedDict):
    id: int
    name: str


class _UserRef(TypedDict):
    """Only what other users may see: never the email."""

    id: int
    first_name: str
    last_name: str


class LogObject(TypedDict):
    """The log object of api/activity.md."""

    id: int
    trail: _TrailRef
    user: _UserRef
    traversed_on: str
    duration_min: int
    distance_km: float
    weather_condition: WeatherCondition
    image_url: str | None
    created_at: str
    updated_at: str


def _utc(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime(TIMESTAMP_FORMAT)


def _log_fields(entry: LogEntry) -> TrailLogEventLog:
    """The part shared by the API object and the ``trail.log.created`` event."""
    return {
        "id": entry.id,
        "user": {"id": entry.user_id, "first_name": entry.user_first_name, "last_name": entry.user_last_name},
        "traversed_on": entry.traversed_on.isoformat(),
        "duration_min": entry.duration_min,
        "distance_km": float(entry.distance_km),  # JSON number, the column is NUMERIC
        "weather_condition": entry.weather_condition,
        "image_url": entry.image_url,
        "created_at": _utc(entry.created_at),
    }


def serialize_log(entry: LogEntry) -> LogObject:
    """The one place where a log becomes its API object."""
    shared = _log_fields(entry)
    return {
        "id": entry.id,
        "trail": {"id": entry.trail_id, "name": entry.trail_name},
        "user": shared["user"],
        "traversed_on": shared["traversed_on"],
        "duration_min": shared["duration_min"],
        "distance_km": shared["distance_km"],
        "weather_condition": entry.weather_condition,
        "image_url": shared["image_url"],
        "created_at": shared["created_at"],
        "updated_at": _utc(entry.updated_at),
    }


def trail_log_created_payload(entry: LogEntry, *, is_new_record: bool) -> TrailLogCreatedPayload:
    """Payload of ``trail.log.created`` (websocket-events.md §5.3)."""
    return {
        "trail_id": entry.trail_id,
        "log": _log_fields(entry),
        "is_new_record": is_new_record,
        "occurred_at": _utc(entry.created_at),
    }


class FollowObject(TypedDict):
    """``data`` of the follow endpoints. Only a count of followers is ever returned, never who they are."""

    trail_id: int
    is_following: bool
    follower_count: int


class FollowedTrailObject(TypedDict):
    trail: _TrailRef
    followed_at: str


def serialize_follow(state: FollowState) -> FollowObject:
    return {"trail_id": state.trail_id, "is_following": state.is_following, "follower_count": state.follower_count}


def serialize_followed(entry: FollowedEntry) -> FollowedTrailObject:
    return {"trail": {"id": entry.trail_id, "name": entry.trail_name}, "followed_at": _utc(entry.followed_at)}
