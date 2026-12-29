"""Weather services used by other modules (docs/contracts/module-interfaces.md, section C4). Owner: C4 Vuk.

``get_weather`` answers from the fresh cache, otherwise calls Open-Meteo and caches the answer; when the API fails it
returns the backup copy (``stale``) or ``unavailable`` (REQ-38 – REQ-44). The circuit breaker in front of the API call
comes in T-2.13 without changing these signatures.
"""

import logging
from datetime import date, datetime
from typing import Final
from zoneinfo import ZoneInfo

from flask import current_app
from redis.exceptions import RedisError

from app.weather import cache
from app.weather.client import (
    FORECAST_DAYS,
    FORECAST_TIMEZONE,
    OpenMeteoClient,
    WeatherApiError,
    WeatherClient,
    WeatherData,
)
from app.weather.types import WeatherResult, WeatherStatus

logger = logging.getLogger(__name__)

MIN_LATITUDE: Final = -90.0
MAX_LATITUDE: Final = 90.0
MIN_LONGITUDE: Final = -180.0
MAX_LONGITUDE: Final = 180.0


def _unavailable() -> WeatherResult:
    """No data at all: "prognoza trenutno nije dostupna" (REQ-42)."""
    return {"status": WeatherStatus.UNAVAILABLE, "current": None, "daily": [], "fetched_at": None}


def _check_coordinates(lat: float, lon: float) -> None:
    if not (MIN_LATITUDE <= lat <= MAX_LATITUDE) or not (MIN_LONGITUDE <= lon <= MAX_LONGITUDE):
        raise ValueError(f"Coordinates out of range: lat={lat}, lon={lon}")


def weather_client() -> WeatherClient:
    """The API client for the current app's settings. Tests replace it (``monkeypatch``) with a fake."""
    config = current_app.config
    return OpenMeteoClient(config["WEATHER_API_URL"], config["WEATHER_TIMEOUT_S"])


def local_today() -> date:
    """Today in the forecast's time zone (the trails are in Serbia; Open-Meteo answers in Europe/Belgrade dates)."""
    return datetime.now(ZoneInfo(FORECAST_TIMEZONE)).date()


def _result(status: WeatherStatus, data: WeatherData) -> WeatherResult:
    """The answer, with the next three days counted from today, not from when the data was fetched: an entry cached
    at 23:50 must not show today as "tomorrow" at 00:10."""
    today = local_today().isoformat()
    upcoming = [day for day in data["daily"] if day["date"] > today][:FORECAST_DAYS]
    return {
        "status": status,
        "current": data["current"],
        "daily": upcoming,
        "fetched_at": data["fetched_at"],
    }


def get_weather(lat: float, lon: float) -> WeatherResult:
    """Current conditions and a 3-day forecast for a peak (REQ-35 – REQ-44).

    Flow: round the coordinates (trails with the same peak share one entry) → fresh cache → on a miss the API (with a
    timeout) → on success write the fresh and the backup entry → on an API failure the backup (``stale``), or
    ``unavailable`` without one.

    Args:
        lat: latitude in [-90, 90]; lon: longitude in [-180, 180] (as stored on the trail, not rounded).

    Returns:
        A ``WeatherResult``. Never raises because of the weather API or Redis (REQ-44): a Redis error is logged and
        gives ``unavailable`` (the API is not called without the cache in front of it).

    Raises:
        ValueError: coordinates out of range (a programming error; trail coordinates are validated on input).
    """
    _check_coordinates(lat, lon)
    rounded_lat, rounded_lon = cache.location(lat, lon)
    try:
        cached = cache.read_fresh(rounded_lat, rounded_lon)
    except RedisError as error:
        logger.warning("Weather cache unavailable: %s", type(error).__name__)
        return _unavailable()
    if cached is not None:
        return _result(WeatherStatus.OK, cached)

    try:
        data = weather_client().fetch(float(rounded_lat), float(rounded_lon))
    except WeatherApiError as error:
        logger.warning("Weather API failed for %s,%s: %s", rounded_lat, rounded_lon, error)
        return _backup(rounded_lat, rounded_lon)

    config = current_app.config
    try:
        cache.store(
            rounded_lat,
            rounded_lon,
            data,
            fresh_ttl_s=config["WEATHER_FRESH_TTL_S"],
            stale_ttl_s=config["WEATHER_STALE_TTL_S"],
        )
    except RedisError as error:
        logger.warning("Could not cache the weather: %s", type(error).__name__)  # the answer is still good
    return _result(WeatherStatus.OK, data)


def _backup(lat: str, lon: str) -> WeatherResult:
    """The backup copy marked ``stale`` (REQ-39, REQ-42), or ``unavailable`` when there is none."""
    try:
        backup = cache.read_stale(lat, lon)
    except RedisError as error:
        logger.warning("Weather backup unavailable: %s", type(error).__name__)
        backup = None
    if backup is None:
        return _unavailable()
    return _result(WeatherStatus.STALE, backup)


def invalidate_weather_cache(lat: float, lon: float) -> None:
    """Delete the fresh and the backup weather entries for a peak (the only manual invalidation, REQ-62).

    Called by C2 after a trail's peak coordinates change, once for the old and once for the new location.
    Coordinates are rounded the same way as in ``get_weather``.

    Raises:
        Nothing. A Redis error is logged; the entries then expire by TTL.
    """
    rounded_lat, rounded_lon = cache.location(lat, lon)
    try:
        cache.delete(rounded_lat, rounded_lon)
    except RedisError as error:
        logger.warning("Could not invalidate the weather cache: %s", type(error).__name__)
