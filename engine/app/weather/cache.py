"""Weather cache in Redis (REQ-38, REQ-39, REQ-59, REQ-62; keys in docs/contracts/redis-keys.md). Owner: C4 Vuk.

Two entries per peak: the fresh one (``WEATHER_FRESH_TTL_S``, 30 min) answers requests, the backup
(``WEATHER_STALE_TTL_S``, 6 h) is shown when the API is unavailable. Coordinates are rounded to two decimals, so trails
with the same peak share one entry.
"""

import json
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Final

from app.infra.redis import get_redis
from app.weather.client import WeatherData

FRESH_PREFIX: Final = "weather:current"
STALE_PREFIX: Final = "weather:stale"
TWO_DECIMALS: Final = Decimal("0.01")


def round_coordinate(value: float) -> str:
    """``43.3851`` -> ``"43.39"``. Half up in decimal (not binary float), and never ``"-0.00"``."""
    rounded = Decimal(str(value)).quantize(TWO_DECIMALS, rounding=ROUND_HALF_UP)
    return "0.00" if rounded == 0 else f"{rounded:.2f}"


def location(lat: float, lon: float) -> tuple[str, str]:
    """The rounded coordinates that identify one cache entry and one API call."""
    return round_coordinate(lat), round_coordinate(lon)


def fresh_key(lat: str, lon: str) -> str:
    return f"{FRESH_PREFIX}:{lat}:{lon}"


def stale_key(lat: str, lon: str) -> str:
    return f"{STALE_PREFIX}:{lat}:{lon}"


def _read(key: str) -> WeatherData | None:
    raw = get_redis().get(key)
    if raw is None:
        return None
    try:
        value: Any = json.loads(raw)
    except ValueError:
        return None  # a damaged entry is a miss; the next successful call overwrites it
    if not isinstance(value, dict) or not {"current", "daily", "fetched_at"} <= value.keys():
        return None
    return WeatherData(value)


def read_fresh(lat: str, lon: str) -> WeatherData | None:
    return _read(fresh_key(lat, lon))


def read_stale(lat: str, lon: str) -> WeatherData | None:
    return _read(stale_key(lat, lon))


def store(lat: str, lon: str, data: WeatherData, *, fresh_ttl_s: int, stale_ttl_s: int) -> None:
    """Write both entries in one round trip after a successful API call."""
    value = json.dumps(data, separators=(",", ":"))
    pipeline = get_redis().pipeline(transaction=False)
    pipeline.set(fresh_key(lat, lon), value, ex=fresh_ttl_s)
    pipeline.set(stale_key(lat, lon), value, ex=stale_ttl_s)
    pipeline.execute()


def delete(lat: str, lon: str) -> None:
    get_redis().delete(fresh_key(lat, lon), stale_key(lat, lon))
