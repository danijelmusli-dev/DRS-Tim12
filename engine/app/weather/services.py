"""Weather services used by other modules (docs/contracts/module-interfaces.md, section C4). Owner: C4 Vuk.

STUB (T-0.10): ``get_weather`` always answers "unavailable" and ``invalidate_weather_cache`` only logs. The Open-Meteo
client, the cache and the circuit breaker replace them in T-1.10 and T-2.13 with the same signatures.
"""

import logging
from typing import Final

from app.weather.types import WeatherResult, WeatherStatus

logger = logging.getLogger(__name__)

MIN_LATITUDE: Final = -90.0
MAX_LATITUDE: Final = 90.0
MIN_LONGITUDE: Final = -180.0
MAX_LONGITUDE: Final = 180.0


def _check_coordinates(lat: float, lon: float) -> None:
    if not (MIN_LATITUDE <= lat <= MAX_LATITUDE) or not (MIN_LONGITUDE <= lon <= MAX_LONGITUDE):
        raise ValueError(f"Coordinates out of range: lat={lat}, lon={lon}")


def get_weather(lat: float, lon: float) -> WeatherResult:
    """Current conditions and a 3-day forecast for a peak (REQ-35 – REQ-44).

    Args:
        lat: latitude in [-90, 90]; lon: longitude in [-180, 180] (as stored on the trail, not rounded).

    Returns:
        A ``WeatherResult``. Never raises because of the weather API or Redis (REQ-44).

    Raises:
        ValueError: coordinates out of range (a programming error; trail coordinates are validated on input).
    """
    _check_coordinates(lat, lon)
    # STUB (T-0.10): replaced in T-1.10.
    logger.debug("weather stub: get_weather lat=%s lon=%s -> unavailable", lat, lon)
    return {"status": WeatherStatus.UNAVAILABLE, "current": None, "daily": [], "fetched_at": None}


def invalidate_weather_cache(lat: float, lon: float) -> None:
    """Delete the fresh and the backup weather entries for a peak (the only manual invalidation, REQ-62).

    Called by C2 after a trail's peak coordinates change, once for the old and once for the new location.

    Raises:
        Nothing. A Redis error is logged; the entries then expire by TTL.
    """
    # STUB (T-0.10): replaced in T-1.10.
    logger.info("weather stub: invalidate lat=%s lon=%s", lat, lon)
