"""Shared activity types (docs/contracts/module-interfaces.md, C3 "Shared types"; api/activity.md)."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum


@dataclass(frozen=True, slots=True)
class FollowedTrail:
    trail_id: int
    name: str
    peak_lat: float  # coordinates of the trail's highest point (REQ-24)
    peak_lon: float
    follower_count: int  # always >= 1


class WeatherCondition(StrEnum):
    """Weather during a traversal (REQ-28)."""

    SUNNY = "sunny"
    CLOUDY = "cloudy"
    RAIN = "rain"
    SNOW = "snow"
    FOG = "fog"


@dataclass(frozen=True, slots=True)
class LogEntry:
    """A traversal log with the names the API shows, copied out of the database session.

    Taking a snapshot before the commit means nothing has to be read again afterwards, so a database error after the
    commit cannot turn a saved log into an error response.
    """

    id: int
    trail_id: int
    trail_name: str
    user_id: int
    user_first_name: str
    user_last_name: str
    traversed_on: date
    duration_min: int
    distance_km: Decimal
    weather_condition: WeatherCondition
    image_url: str | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class FollowState:
    trail_id: int
    is_following: bool
    follower_count: int


@dataclass(frozen=True, slots=True)
class FollowedEntry:
    trail_id: int
    trail_name: str
    followed_at: datetime
