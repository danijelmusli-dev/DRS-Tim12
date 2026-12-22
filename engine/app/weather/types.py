"""Weather types shared with other modules (docs/contracts/module-interfaces.md, section C4, "Shared types")."""

from enum import StrEnum
from typing import TypedDict


class WeatherStatus(StrEnum):
    OK = "ok"  # fresh data (cache younger than WEATHER_FRESH_TTL_S, or a successful API call)
    STALE = "stale"  # API unavailable, backup copy returned ("podaci možda nisu aktuelni", REQ-42)
    UNAVAILABLE = "unavailable"  # API unavailable and no backup ("prognoza trenutno nije dostupna", REQ-42)


class CurrentConditions(TypedDict):
    temperature_c: float
    wind_speed_kmh: float
    precipitation_mm: float
    visibility_m: float | None  # None when the model gives no visibility for that point
    weather_code: int  # WMO code (Open-Meteo `weather_code`)


class DailyForecast(TypedDict):
    date: str  # ISO date, Europe/Belgrade calendar day
    temperature_max_c: float
    temperature_min_c: float
    precipitation_sum_mm: float
    wind_speed_max_kmh: float
    weather_code: int


class WeatherResult(TypedDict):
    status: WeatherStatus
    current: CurrentConditions | None  # None only when status is UNAVAILABLE
    daily: list[DailyForecast]  # exactly 3 items (the next three days, REQ-35), [] when UNAVAILABLE
    fetched_at: str | None  # ISO 8601 UTC time of the API call the data came from


class StormEventType(StrEnum):
    THUNDERSTORM = "thunderstorm"
    STRONG_WIND = "strong_wind"
    HEAVY_PRECIPITATION = "heavy_precipitation"
