"""get_followed_trails stub and the shared activity types (module-interfaces.md, C3)."""

import dataclasses
import inspect
import logging

import pytest

from app.activity import services
from app.activity.services import get_followed_trails
from app.activity.types import FollowedTrail, WeatherCondition


def test_get_followed_trails_signature() -> None:
    signature = inspect.signature(get_followed_trails)
    assert not signature.parameters
    assert signature.return_annotation == list[FollowedTrail]


def test_get_followed_trails_stub_returns_empty_list(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG, logger=services.__name__):
        result = get_followed_trails()
    assert result == []
    assert "activity stub" in caplog.text


def test_get_followed_trails_returns_a_new_list_each_call() -> None:
    first = get_followed_trails()
    first.append(FollowedTrail(1, "x", 0.0, 0.0, 1))
    assert get_followed_trails() == []


def test_followed_trail_fields_and_immutability() -> None:
    trail = FollowedTrail(trail_id=42, name="Midžor", peak_lat=43.3961, peak_lon=22.6806, follower_count=3)
    assert [field.name for field in dataclasses.fields(FollowedTrail)] == [
        "trail_id",
        "name",
        "peak_lat",
        "peak_lon",
        "follower_count",
    ]
    with pytest.raises(dataclasses.FrozenInstanceError):
        trail.name = "other"  # type: ignore[misc]


def test_weather_condition_values() -> None:
    assert {item.value for item in WeatherCondition} == {"sunny", "cloudy", "rain", "snow", "fog"}
