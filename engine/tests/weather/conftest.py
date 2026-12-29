"""Fixtures of the weather tests: a sample Open-Meteo answer and a fake API client that counts its calls."""

from copy import deepcopy
from datetime import date
from typing import Any

import pytest

from app.weather import services
from app.weather.client import WeatherApiError, WeatherData, parse_forecast
from tests.auth.conftest import bearer, log_in, make_user  # noqa: F401
from tests.c1_fixtures import users_db  # noqa: F401
from tests.trails.conftest import headers_for, trail_body, trails_client, trails_db  # noqa: F401

TODAY = "2026-12-22"
NEXT_DAYS = ["2026-12-23", "2026-12-24", "2026-12-25"]
EXTRA_DAY = "2026-12-26"


def open_meteo_answer() -> dict[str, Any]:
    """What Open-Meteo sends for ``current`` + ``daily`` with ``forecast_days=5`` (today first)."""
    return {
        "latitude": 43.39,
        "longitude": 22.68,
        "timezone": "Europe/Belgrade",
        "current": {
            "time": "2026-12-22T18:00",
            "interval": 900,
            "temperature_2m": -4.2,
            "wind_speed_10m": 38.5,
            "precipitation": 0.4,
            "visibility": 1800.0,
            "weather_code": 71,
        },
        "daily": {
            "time": [TODAY, *NEXT_DAYS, EXTRA_DAY],
            "weather_code": [71, 73, 3, 61, 0],
            "temperature_2m_max": [-2.0, -1.0, 0.5, 2.1, 3.4],
            "temperature_2m_min": [-9.0, -8.3, -6.0, -4.4, -3.0],
            "precipitation_sum": [3.0, 6.2, 0.0, 1.1, 0.0],
            "wind_speed_10m_max": [60.0, 52.0, 24.1, 30.7, 12.5],
        },
    }


class FakeClient:
    """Stands in for Open-Meteo: answers with the sample, or fails when ``failing`` is set."""

    def __init__(self) -> None:
        self.calls: list[tuple[float, float]] = []
        self.failing = False

    def fetch(self, lat: float, lon: float) -> WeatherData:
        self.calls.append((lat, lon))
        if self.failing:
            raise WeatherApiError("HTTP 503")
        return parse_forecast(deepcopy(open_meteo_answer()))


@pytest.fixture(autouse=True)
def today_in_belgrade(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pin "today" to the sample's first day, so the tests do not depend on the calendar."""
    monkeypatch.setattr(services, "local_today", lambda: date.fromisoformat(TODAY))


@pytest.fixture
def fake_api(monkeypatch: pytest.MonkeyPatch) -> FakeClient:
    client = FakeClient()
    monkeypatch.setattr(services, "weather_client", lambda: client)
    return client
