"""Open-Meteo HTTP client (REQ-36, REQ-37, REQ-40). Owner: C4 Vuk.

Only the Engine talks to the weather API. Every call has a timeout, and every failure (network, timeout, broken HTTP,
HTTP error, unexpected or invalid JSON) becomes ``WeatherApiError``, so the caller has one thing to handle and the
trail page never gets a 500 because of the weather (REQ-44). No API key is needed.
"""

import http.client
import json
import logging
import math
import time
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
# Days asked for: today, the next three, and one more, so an answer cached before midnight still holds the next three
# days after it (the backup lives 6 hours). The service picks the days after today when it answers.
REQUESTED_DAYS: Final = FORECAST_DAYS + 2
CURRENT_VARIABLES: Final = ("temperature_2m", "wind_speed_10m", "precipitation", "visibility", "weather_code")
DAILY_VARIABLES: Final = (
    "weather_code",
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "wind_speed_10m_max",
)
MAX_RESPONSE_BYTES: Final = 1024 * 1024  # a 5-day forecast is a few kB; anything larger is not Open-Meteo
READ_CHUNK_BYTES: Final = 64 * 1024
MIN_WEATHER_CODE: Final = 0
MAX_WEATHER_CODE: Final = 99  # WMO 4677 present-weather codes
USER_AGENT: Final = "DRS-Tim12-Engine (hiking trails platform)"


class WeatherApiError(Exception):
    """The weather API could not give a usable forecast (unreachable, timeout, HTTP error, unexpected answer)."""


class WeatherData(dict[str, Any]):
    """``current``, ``daily`` and ``fetched_at`` of one successful API call. ``daily`` holds every day of the answer,
    today included; ``get_weather`` picks the next three days when it answers."""


class WeatherClient(Protocol):
    def fetch(self, lat: float, lon: float) -> WeatherData: ...


class OpenMeteoClient:
    """Calls ``WEATHER_API_URL``. ``timeout_s`` limits the connection and every read, and the whole body must arrive
    within ``timeout_s`` of the answer starting, so a server that trickles bytes cannot hold a request for long."""

    def __init__(self, base_url: str, timeout_s: float) -> None:
        self._base_url = base_url
        self._timeout_s = timeout_s

    def fetch(self, lat: float, lon: float) -> WeatherData:
        """Current conditions and the daily forecast at ``lat``/``lon``.

        Raises:
            WeatherApiError: on any failure; the message never contains the response body.
        """
        url = f"{self._base_url}?{urllib.parse.urlencode(self._query(lat, lon))}"
        request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": USER_AGENT})  # noqa: S310
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_s) as response:  # noqa: S310  (URL from config)
                body = self._read_body(response, deadline=time.monotonic() + self._timeout_s)
        except urllib.error.HTTPError as error:
            raise WeatherApiError(f"HTTP {error.code}") from None
        # OSError covers URLError, timeouts and resets; HTTPException covers a broken HTTP answer
        # (an invalid status line, a chunked body cut off half-way, ...).
        except (OSError, http.client.HTTPException) as error:
            raise WeatherApiError(type(error).__name__) from None
        return parse_forecast(_decode_json(body))

    @staticmethod
    def _read_body(response: http.client.HTTPResponse, deadline: float) -> bytes:
        chunks: list[bytes] = []
        size = 0
        while chunk := response.read1(READ_CHUNK_BYTES):
            size += len(chunk)
            if size > MAX_RESPONSE_BYTES:
                raise WeatherApiError("response too large")
            if time.monotonic() > deadline:
                raise WeatherApiError("response too slow")
            chunks.append(chunk)
        return b"".join(chunks)

    @staticmethod
    def _query(lat: float, lon: float) -> dict[str, str]:
        return {
            "latitude": f"{lat:.2f}",
            "longitude": f"{lon:.2f}",
            "current": ",".join(CURRENT_VARIABLES),
            "daily": ",".join(DAILY_VARIABLES),
            "timezone": FORECAST_TIMEZONE,
            "forecast_days": str(REQUESTED_DAYS),
        }


def _reject_constant(name: str) -> float:
    raise WeatherApiError(f"non-finite number {name} in the answer")


def _decode_json(body: bytes) -> Any:
    """JSON without NaN / Infinity: they are not valid JSON and would reach the browser that way."""
    try:
        return json.loads(body, parse_constant=_reject_constant)
    except (ValueError, RecursionError):  # ValueError includes UnicodeDecodeError; RecursionError: absurd nesting
        raise WeatherApiError("response is not JSON") from None


def _number(values: dict[str, Any], key: str) -> float:
    value = values.get(key)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise WeatherApiError(f"missing or non-numeric {key}")
    try:
        number = float(value)  # OverflowError for an integer with hundreds of digits
    except OverflowError:
        raise WeatherApiError(f"{key} out of range") from None
    if not math.isfinite(number):  # 1e999 parses as infinity
        raise WeatherApiError(f"{key} is not a finite number")
    return number


def _optional_number(values: dict[str, Any], key: str) -> float | None:
    return None if values.get(key) is None else _number(values, key)


def _code(values: dict[str, Any], key: str) -> int:
    code = _number(values, key)
    if not code.is_integer() or not MIN_WEATHER_CODE <= code <= MAX_WEATHER_CODE:
        raise WeatherApiError(f"{key} is not a WMO weather code")
    return int(code)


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
    if not isinstance(dates, list) or len(dates) < REQUESTED_DAYS:
        raise WeatherApiError("daily forecast too short")
    columns: dict[str, Sequence[Any]] = {}
    for name in ("time", *DAILY_VARIABLES):
        column = daily.get(name)
        if not isinstance(column, list) or len(column) != len(dates):
            raise WeatherApiError(f"daily {name} missing or of the wrong length")
        columns[name] = column
    days: list[DailyForecast] = []
    for index in range(len(dates)):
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
        WeatherApiError: the answer does not have the expected shape or holds a value that is not a finite number.
    """
    if not isinstance(payload, dict):
        raise WeatherApiError("answer is not a JSON object")
    return WeatherData(current=_current(payload), daily=_daily(payload), fetched_at=utc_now_iso())
