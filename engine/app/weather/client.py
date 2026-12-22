"""Open-Meteo HTTP client (REQ-36, REQ-37, REQ-40). Owner: C4 Vuk.

Only the Engine talks to the weather API. Every call has a timeout, and every failure (network, timeout, HTTP error,
unexpected JSON) becomes ``WeatherApiError``, so the caller has one thing to handle. No API key is needed.
"""

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, Final, Protocol

from app.weather.types import CurrentConditions, DailyForecast

logger = logging.getLogger(__name__)

FORECAST_TIMEZONE: Final = "Europe/Belgrade"
FORECAST_DAYS: Final = 3  # the next three days after today (REQ-35); today is covered by the current conditions
CURRENT_VARIABLES: Final = ("temperature_2m", "wind_speed_10m", "precipitation", "visibility", "weather_code")
DAILY_VARIABLES: Final = (
    "weather_code",
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "wind_speed_10m_max",
)
MAX_RESPONSE_BYTES: Final = 1024 * 1024  # a 4-day forecast is a few kB; anything larger is not Open-Meteo
USER_AGENT: Final = "DRS-Tim12-Engine (hiking trails platform)"


class WeatherApiError(Exception):
    """The weather API could not give a usable forecast (unreachable, timeout, HTTP error, unexpected answer)."""


class WeatherData(dict[str, Any]):
    """``current``, ``daily`` and ``fetched_at`` of one successful API call (``WeatherResult`` without ``status``)."""


class WeatherClient(Protocol):
    def fetch(self, lat: float, lon: float) -> WeatherData: ...


class OpenMeteoClient:
    """Calls ``WEATHER_API_URL`` with a timeout of ``timeout_s`` seconds for the connection and every read."""

    def __init__(self, base_url: str, timeout_s: float) -> None:
        self._base_url = base_url
        self._timeout_s = timeout_s

    def fetch(self, lat: float, lon: float) -> WeatherData:
        """Current conditions and the next three days at ``lat``/``lon``.

        Raises:
            WeatherApiError: on any failure; the message never contains the response body.
        """
        url = f"{self._base_url}?{urllib.parse.urlencode(self._query(lat, lon))}"
        request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": USER_AGENT})  # noqa: S310
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_s) as response:  # noqa: S310  (URL from config)
                body = response.read(MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as error:
            raise WeatherApiError(f"HTTP {error.code}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise WeatherApiError(type(error).__name__) from None
        if len(body) > MAX_RESPONSE_BYTES:
            raise WeatherApiError("response too large")
        try:
            payload = json.loads(body)
        except ValueError:
            raise WeatherApiError("response is not JSON") from None
        return parse_forecast(payload)

    @staticmethod
    def _query(lat: float, lon: float) -> dict[str, str]:
        return {
            "latitude": f"{lat:.2f}",
            "longitude": f"{lon:.2f}",
            "current": ",".join(CURRENT_VARIABLES),
            "daily": ",".join(DAILY_VARIABLES),
            "timezone": FORECAST_TIMEZONE,
            # Today plus the next three days; today is dropped when the answer is read.
            "forecast_days": str(FORECAST_DAYS + 1),
        }


def _number(values: dict[str, Any], key: str) -> float:
    value = values.get(key)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise WeatherApiError(f"missing or non-numeric {key}")
    return float(value)


def _optional_number(values: dict[str, Any], key: str) -> float | None:
    return None if values.get(key) is None else _number(values, key)


def _code(values: dict[str, Any], key: str) -> int:
    return int(_number(values, key))


def _current(payload: dict[str, Any]) -> CurrentConditions:
    current = payload.get("current")
    if not isinstance(current, dict):
        raise WeatherApiError("no current conditions")
    return {
        "temperature_c": _number(current, "temperature_2m"),
        "wind_speed_kmh": _number(current, "wind_speed_10m"),
        "precipitation_mm": _number(current, "precipitation"),
        "visibility_m": _optional_number(current, "visibility"),
        "weather_code": _code(current, "weather_code"),
    }


def _daily(payload: dict[str, Any]) -> list[DailyForecast]:
    daily = payload.get("daily")
    if not isinstance(daily, dict):
        raise WeatherApiError("no daily forecast")
    dates = daily.get("time")
    if not isinstance(dates, list) or len(dates) < FORECAST_DAYS + 1:
        raise WeatherApiError("daily forecast too short")
    columns: dict[str, Sequence[Any]] = {}
    for name in ("time", *DAILY_VARIABLES):
        column = daily.get(name)
        if not isinstance(column, list) or len(column) != len(dates):
            raise WeatherApiError(f"daily {name} missing or of the wrong length")
        columns[name] = column
    days: list[DailyForecast] = []
    for index in range(1, FORECAST_DAYS + 1):  # index 0 is today
        day = {name: column[index] for name, column in columns.items()}
        if not isinstance(day["time"], str):
            raise WeatherApiError("daily date is not text")
        days.append(
            {
                "date": day["time"],
                "temperature_max_c": _number(day, "temperature_2m_max"),
                "temperature_min_c": _number(day, "temperature_2m_min"),
                "precipitation_sum_mm": _number(day, "precipitation_sum"),
                "wind_speed_max_kmh": _number(day, "wind_speed_10m_max"),
                "weather_code": _code(day, "weather_code"),
            }
        )
    return days


def utc_now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_forecast(payload: Any) -> WeatherData:
    """Turn an Open-Meteo answer into ``WeatherData``.

    Raises:
        WeatherApiError: the answer does not have the expected shape.
    """
    if not isinstance(payload, dict):
        raise WeatherApiError("answer is not a JSON object")
    return WeatherData(current=_current(payload), daily=_daily(payload), fetched_at=utc_now_iso())
