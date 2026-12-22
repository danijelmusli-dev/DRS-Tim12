"""Weather stubs (T-0.10): signatures and answers from module-interfaces.md, section C4."""

from typing import get_args

import pytest

from app.notifications.types import StormEventTypeValue
from app.weather.services import get_weather, invalidate_weather_cache
from app.weather.types import StormEventType, WeatherStatus


def test_get_weather_stub_is_unavailable() -> None:
    assert get_weather(43.38, 22.68) == {"status": "unavailable", "current": None, "daily": [], "fetched_at": None}


@pytest.mark.parametrize(("lat", "lon"), [(90.0001, 0.0), (-90.0001, 0.0), (0.0, 180.0001), (0.0, -180.0001)])
def test_get_weather_rejects_coordinates_out_of_range(lat: float, lon: float) -> None:
    with pytest.raises(ValueError, match="out of range"):
        get_weather(lat, lon)


@pytest.mark.parametrize(("lat", "lon"), [(90.0, 180.0), (-90.0, -180.0), (0.0, 0.0)])
def test_get_weather_accepts_the_boundaries(lat: float, lon: float) -> None:
    assert get_weather(lat, lon)["status"] == WeatherStatus.UNAVAILABLE


def test_invalidate_weather_cache_stub_logs_and_returns_none(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level("INFO", logger="app.weather.services"):
        assert invalidate_weather_cache(43.38, 22.68) is None  # type: ignore[func-returns-value]

    assert "weather stub: invalidate" in caplog.text


def test_status_values_match_the_api_contract() -> None:
    assert {status.value for status in WeatherStatus} == {"ok", "stale", "unavailable"}


def test_storm_event_types_match_c3s_notification_payload() -> None:
    # C3 copies these values (notifications/types.py) so it does not import the weather module; they must not drift.
    assert {event.value for event in StormEventType} == set(get_args(StormEventTypeValue))
