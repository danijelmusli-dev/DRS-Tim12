"""Trail input and output of the trails module (docs/contracts/api/trails.md, "Trail object" and "Trail input")."""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Final

from marshmallow import EXCLUDE, RAISE, Schema, ValidationError, fields, post_load, validate

from app.social.types import TrailCounts, TrailSocial
from app.trails.models import (
    EQUIPMENT_LENGTH,
    SECTION_DESCRIPTION_LENGTH,
    TRAIL_NAME_LENGTH,
    Massif,
    Trail,
)
from app.trails.types import Difficulty, Season, StartTimeOfDay, TagCode, TrailType
from app.users.fields import TrimmedString, no_control_characters
from app.users.models import User

NAME_MIN_LENGTH: Final = 3
MAX_SECTIONS: Final = 50
MAX_TAGS: Final = len(TagCode)  # without duplicates there cannot be more
MAX_DATABASE_ID: Final = 2**31 - 1  # ids are 32-bit INTEGER columns
LENGTH_KM_MAX: Final = Decimal(1000)
LENGTH_KM_DECIMALS: Final = 2
MULTILINE_CONTROLS: Final = str.maketrans("", "", "\n\t")
TIMESTAMP_FORMAT: Final = "%Y-%m-%dT%H:%M:%SZ"


@dataclass(frozen=True, slots=True)
class TrailInput:
    """Validated body of a trail create or update request."""

    name: str
    massif_id: int
    trail_type: TrailType
    length_km: Decimal
    ascent_m: int
    peak_elevation_m: int
    peak_lat: float
    peak_lon: float
    season: Season
    start_time_of_day: StartTimeOfDay
    duration_min: int
    difficulty: Difficulty
    group_size: int
    equipment: str
    section_descriptions: tuple[str, ...]
    tags: tuple[TagCode, ...]


@dataclass(frozen=True, slots=True)
class TrailFilters:
    """Validated filters of ``GET /api/trails``; ``None`` means "no filter"."""

    q: str | None = None
    massif_id: int | None = None
    difficulty: Difficulty | None = None
    trail_type: TrailType | None = None


class JsonInteger(fields.Integer):
    """A JSON integer. Strings, booleans and fractions are refused instead of being converted."""

    def _deserialize(self, value: Any, attr: str | None, data: Any, **kwargs: Any) -> int:
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValidationError("Must be a whole number.")
        return value


class JsonNumber(fields.Float):
    """A finite JSON number. Strings and booleans are refused instead of being converted."""

    def _deserialize(self, value: Any, attr: str | None, data: Any, **kwargs: Any) -> float:
        if not isinstance(value, int | float) or isinstance(value, bool) or not -math.inf < value < math.inf:
            raise ValidationError("Must be a number.")
        return float(super()._deserialize(value, attr, data, **kwargs))


class LengthKm(JsonNumber):
    """``length_km``: greater than 0, at most 1000, at most 2 decimals. Loads as ``Decimal``."""

    def _deserialize(self, value: Any, attr: str | None, data: Any, **kwargs: Any) -> Any:
        number = super()._deserialize(value, attr, data, **kwargs)
        length = Decimal(str(number))
        if not 0 < length <= LENGTH_KM_MAX:
            raise ValidationError(f"Must be greater than 0 and at most {LENGTH_KM_MAX}.")
        if length != round(length, LENGTH_KM_DECIMALS):
            raise ValidationError(f"At most {LENGTH_KM_DECIMALS} decimals.")
        return length


class MultilineText(fields.String):
    """Trimmed text that may contain line breaks and tabs, but no other control or invisible characters."""

    def _deserialize(self, value: Any, attr: str | None, data: Any, **kwargs: Any) -> str:
        text = super()._deserialize(value, attr, data, **kwargs).replace("\r\n", "\n").strip()
        no_control_characters(text.translate(MULTILINE_CONTROLS))
        return text


class BoundedList(fields.List[Any]):
    """A list that is refused for its length before any item is validated, so a huge array costs nothing."""

    def __init__(self, inner: fields.Field[Any], *, max_items: int, **kwargs: Any) -> None:
        super().__init__(inner, **kwargs)
        self.max_items = max_items

    def _deserialize(self, value: Any, attr: str | None, data: Any, **kwargs: Any) -> list[Any]:
        if isinstance(value, list) and len(value) > self.max_items:
            raise ValidationError(f"At most {self.max_items} items.")
        return super()._deserialize(value, attr, data, **kwargs)


def _no_duplicates(values: list[Any]) -> None:
    if len(set(values)) != len(values):
        raise ValidationError("Duplicate values are not allowed.")


def _integer(minimum: int, maximum: int) -> JsonInteger:
    return JsonInteger(required=True, validate=validate.Range(min=minimum, max=maximum))


def _coordinate(limit: int) -> JsonNumber:
    return JsonNumber(required=True, validate=validate.Range(min=-limit, max=limit))


class SectionSchema(Schema):
    class Meta:
        unknown = RAISE

    description = MultilineText(required=True, validate=validate.Length(min=1, max=SECTION_DESCRIPTION_LENGTH))


class TrailInputSchema(Schema):
    """Body of ``POST /api/trails`` and ``PUT /api/trails/{id}``. Unknown fields (including ``author_id``) are refused."""

    class Meta:
        unknown = RAISE

    name = TrimmedString(
        required=True,
        validate=[validate.Length(min=NAME_MIN_LENGTH, max=TRAIL_NAME_LENGTH), no_control_characters],
    )
    massif_id = _integer(1, MAX_DATABASE_ID)
    trail_type = fields.Enum(TrailType, by_value=True, required=True)
    length_km = LengthKm(required=True)
    ascent_m = _integer(0, 20_000)
    peak_elevation_m = _integer(0, 9_000)
    peak_lat = _coordinate(90)
    peak_lon = _coordinate(180)
    season = fields.Enum(Season, by_value=True, required=True)
    start_time_of_day = fields.Enum(StartTimeOfDay, by_value=True, required=True)
    duration_min = _integer(1, 43_200)
    difficulty = fields.Enum(Difficulty, by_value=True, required=True)
    group_size = _integer(1, 100)
    equipment = MultilineText(required=True, validate=validate.Length(min=1, max=EQUIPMENT_LENGTH))
    sections = BoundedList(
        fields.Nested(SectionSchema), max_items=MAX_SECTIONS, required=True, validate=validate.Length(min=1)
    )
    tags = BoundedList(
        fields.Enum(TagCode, by_value=True), max_items=MAX_TAGS, load_default=list, validate=_no_duplicates
    )

    @post_load
    def to_trail_input(self, data: dict[str, Any], **_kwargs: Any) -> TrailInput:
        sections = data.pop("sections")
        tags = data.pop("tags")
        return TrailInput(
            **data,
            section_descriptions=tuple(section["description"] for section in sections),
            tags=tuple(tags),
        )


class TrailFiltersSchema(Schema):
    """Query of ``GET /api/trails``; ``sort``, ``page`` and ``per_page`` are read by the shared pagination helper."""

    class Meta:
        unknown = EXCLUDE

    q = TrimmedString(validate=[validate.Length(max=TRAIL_NAME_LENGTH), no_control_characters])
    massif_id = fields.Integer(validate=validate.Range(min=1, max=MAX_DATABASE_ID))
    difficulty = fields.Enum(Difficulty, by_value=True)
    trail_type = fields.Enum(TrailType, by_value=True)

    @post_load
    def to_filters(self, data: dict[str, Any], **_kwargs: Any) -> TrailFilters:
        return TrailFilters(**{**data, "q": data.get("q") or None})


def massif_object(massif: Massif) -> dict[str, Any]:
    return {"id": massif.id, "name": massif.name}


def _timestamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime(TIMESTAMP_FORMAT)


def trail_object(trail: Trail, author: User, social: TrailSocial) -> Mapping[str, Any]:
    """The full "Trail object" of the API."""
    tag_order = list(TagCode)
    return {
        "id": trail.id,
        "name": trail.name,
        "massif": massif_object(trail.massif),
        "trail_type": trail.trail_type.value,
        "length_km": float(trail.length_km),
        "ascent_m": trail.ascent_m,
        "peak_elevation_m": trail.peak_elevation_m,
        "peak_lat": trail.peak_lat,
        "peak_lon": trail.peak_lon,
        "season": trail.season.value,
        "start_time_of_day": trail.start_time_of_day.value,
        "duration_min": trail.duration_min,
        "difficulty": trail.difficulty.value,
        "group_size": trail.group_size,
        "equipment": trail.equipment,
        "sections": [{"position": s.position, "description": s.description} for s in trail.sections],
        "tags": [tag.value for tag in sorted((tag.code for tag in trail.tags), key=tag_order.index)],
        "image_url": trail.image_url,
        "author": {"id": author.id, "first_name": author.first_name, "last_name": author.last_name},
        "avg_rating": social.avg_rating,
        "rating_count": social.rating_count,
        "favorites_count": social.favorites_count,
        "my_rating": social.my_rating,
        "is_favorite": social.is_favorite,
        "created_at": _timestamp(trail.created_at),
        "updated_at": _timestamp(trail.updated_at),
    }


def trail_summary_object(trail: Trail, author: User, counts: TrailCounts) -> Mapping[str, Any]:
    """The "Trail summary" of the API (list rows)."""
    return {
        "id": trail.id,
        "name": trail.name,
        "massif": massif_object(trail.massif),
        "trail_type": trail.trail_type.value,
        "length_km": float(trail.length_km),
        "ascent_m": trail.ascent_m,
        "peak_elevation_m": trail.peak_elevation_m,
        "difficulty": trail.difficulty.value,
        "duration_min": trail.duration_min,
        "image_url": trail.image_url,
        "author": {"id": author.id, "first_name": author.first_name, "last_name": author.last_name},
        "avg_rating": counts.avg_rating,
        "rating_count": counts.rating_count,
        "favorites_count": counts.favorites_count,
    }
