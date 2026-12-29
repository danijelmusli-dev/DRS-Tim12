"""get_weather / invalidate_weather_cache (REQ-38, REQ-39, REQ-42, REQ-44, REQ-62)."""

from datetime import date

import pytest
from flask import Flask

from app.infra.redis import get_redis
from app.weather import services
from app.weather.services import get_weather, invalidate_weather_cache
from app.weather.types import WeatherStatus
from tests.weather.conftest import EXTRA_DAY, NEXT_DAYS, FakeClient

FRESH = "weather:current:43.39:22.68"
STALE = "weather:stale:43.39:22.68"


@pytest.mark.parametrize(("lat", "lon"), [(90.0001, 0.0), (-90.0001, 0.0), (0.0, 180.0001), (0.0, -180.0001)])
def test_coordinates_out_of_range_are_a_programming_error(lat: float, lon: float) -> None:
    with pytest.raises(ValueError, match="out of range"):
        get_weather(lat, lon)


def test_redis_down_gives_unavailable_and_no_api_call(app: Flask, fake_api: FakeClient) -> None:
    with app.app_context():  # the unit app points at a Redis that refuses connections
        result = get_weather(43.3851, 22.6829)

    assert result == {"status": "unavailable", "current": None, "daily": [], "fetched_at": None}
    assert fake_api.calls == []


def test_invalidate_with_redis_down_does_not_raise(app: Flask) -> None:
    with app.app_context():
        invalidate_weather_cache(43.3851, 22.6829)


@pytest.mark.integration
@pytest.mark.usefixtures("integration_app")
def test_first_call_asks_the_api_and_fills_both_entries(fake_api: FakeClient) -> None:
    result = get_weather(43.3851, 22.6829)

    assert result["status"] == WeatherStatus.OK
    assert [day["date"] for day in result["daily"]] == NEXT_DAYS
    assert fake_api.calls == [(43.39, 22.68)]  # rounded coordinates, so one call serves the whole peak
    redis = get_redis()
    assert 0 < redis.ttl(FRESH) <= 1800
    assert 1800 < redis.ttl(STALE) <= 21600


@pytest.mark.integration
@pytest.mark.usefixtures("integration_app")
def test_second_call_within_ttl_does_not_call_the_api(fake_api: FakeClient) -> None:
    first = get_weather(43.3851, 22.6829)
    second = get_weather(43.3899, 22.6801)  # another trail with the same peak

    assert len(fake_api.calls) == 1  # T-1.10 acceptance: mock call counter = 1
    assert second == first


@pytest.mark.integration
@pytest.mark.usefixtures("integration_app")
def test_api_failure_with_a_backup_gives_stale_data(fake_api: FakeClient) -> None:
    fresh = get_weather(43.3851, 22.6829)
    get_redis().delete(FRESH)  # the fresh entry expired, the 6 h backup is still there
    fake_api.failing = True

    result = get_weather(43.3851, 22.6829)

    assert result["status"] == WeatherStatus.STALE  # REQ-39, REQ-42: "podaci možda nisu aktuelni"
    assert result["current"] == fresh["current"]
    assert result["daily"] == fresh["daily"]
    assert result["fetched_at"] == fresh["fetched_at"]  # shows how old the data is


@pytest.mark.integration
@pytest.mark.usefixtures("integration_app")
def test_api_failure_without_a_backup_gives_unavailable(fake_api: FakeClient) -> None:
    fake_api.failing = True

    result = get_weather(43.3851, 22.6829)

    assert result == {"status": "unavailable", "current": None, "daily": [], "fetched_at": None}
    assert not get_redis().exists(FRESH, STALE)


@pytest.mark.integration
@pytest.mark.usefixtures("integration_app")
def test_damaged_cache_entry_counts_as_a_miss(fake_api: FakeClient) -> None:
    get_redis().set(FRESH, "{not json", ex=60)

    assert get_weather(43.3851, 22.6829)["status"] == WeatherStatus.OK
    assert len(fake_api.calls) == 1


@pytest.mark.integration
@pytest.mark.usefixtures("integration_app")
def test_invalidate_deletes_both_entries_of_the_peak(fake_api: FakeClient) -> None:
    get_weather(43.3851, 22.6829)

    invalidate_weather_cache(43.3899, 22.6801)  # same rounded peak

    assert not get_redis().exists(FRESH, STALE)
    get_weather(43.3851, 22.6829)
    assert len(fake_api.calls) == 2


@pytest.mark.integration
@pytest.mark.usefixtures("integration_app")
def test_entry_cached_before_midnight_still_shows_the_next_three_days(
    fake_api: FakeClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    get_weather(43.3851, 22.6829)  # cached on 2026-12-22 with days 22 .. 26
    monkeypatch.setattr(services, "local_today", lambda: date(2026, 12, 23))  # past midnight, entry still fresh

    result = get_weather(43.3851, 22.6829)

    assert len(fake_api.calls) == 1  # from the cache
    assert [day["date"] for day in result["daily"]] == ["2026-12-24", "2026-12-25", EXTRA_DAY]
