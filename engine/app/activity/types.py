"""Shared activity types (docs/contracts/module-interfaces.md, C3 "Shared types"; api/activity.md)."""

from dataclasses import dataclass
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
