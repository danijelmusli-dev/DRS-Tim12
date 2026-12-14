"""Notification types and event keys (module-interfaces.md, C3 "Shared types" and "Event keys")."""

from datetime import UTC, date, datetime, timedelta, timezone
from enum import Enum, StrEnum
from typing import Any, get_type_hints

import pytest

from app.notifications.keys import storm_event_key, trail_log_event_key
from app.notifications.types import (
    STORM_EVENT_TYPES,
    NotificationType,
    RealtimeUnavailable,
    StormAlertNotificationPayload,
    TrailLogNotificationPayload,
)

BELGRADE_WINTER = timezone(timedelta(hours=1))


def test_notification_type_values() -> None:
    assert {item.value for item in NotificationType} == {"trail_log", "storm_alert"}
    assert NotificationType("trail_log") is NotificationType.TRAIL_LOG


def test_realtime_unavailable_is_an_exception() -> None:
    assert issubclass(RealtimeUnavailable, Exception)


def test_storm_event_types_match_c4() -> None:
    assert frozenset({"thunderstorm", "strong_wind", "heavy_precipitation"}) == STORM_EVENT_TYPES


def test_payload_keys_per_type() -> None:
    assert set(get_type_hints(TrailLogNotificationPayload)) == {"trail_name", "log_id", "logged_by", "duration_min"}
    assert set(get_type_hints(StormAlertNotificationPayload)) == {"trail_name", "event_type", "starts_at", "ends_at"}


def test_trail_log_event_key() -> None:
    assert trail_log_event_key(311) == "trail_log:311"


@pytest.mark.parametrize("log_id", [0, -5, True, "311", None])
def test_trail_log_event_key_rejects_invalid_id(log_id: Any) -> None:
    with pytest.raises(ValueError, match="log_id must be a positive integer"):
        trail_log_event_key(log_id)


def test_storm_event_key_uses_utc_start_date() -> None:
    starts_at = datetime(2026, 12, 11, 14, 0, tzinfo=UTC)
    assert storm_event_key(42, "thunderstorm", starts_at) == "storm:42:thunderstorm:2026-12-11"


def test_storm_event_key_converts_local_time_to_utc_date() -> None:
    # 00:30 in Belgrade (UTC+1) is still the previous day in UTC.
    starts_at = datetime(2026, 12, 12, 0, 30, tzinfo=BELGRADE_WINTER)
    assert storm_event_key(42, "strong_wind", starts_at) == "storm:42:strong_wind:2026-12-11"


def test_storm_event_key_utc_midnight_boundary() -> None:
    assert storm_event_key(1, "heavy_precipitation", datetime(2026, 12, 11, 23, 59, 59, tzinfo=UTC)).endswith(
        ":2026-12-11"
    )
    assert storm_event_key(1, "heavy_precipitation", datetime(2026, 12, 12, 0, 0, tzinfo=UTC)).endswith(":2026-12-12")


class StormEventType(StrEnum):  # same shape as C4's enum in engine/app/weather/types.py
    THUNDERSTORM = "thunderstorm"


class LegacyStormEventType(str, Enum):  # format() of such a member gives "LegacyStormEventType.THUNDERSTORM"
    THUNDERSTORM = "thunderstorm"


@pytest.mark.parametrize("member", [StormEventType.THUNDERSTORM, LegacyStormEventType.THUNDERSTORM])
def test_storm_event_key_uses_plain_value_of_enum_member(member: str) -> None:
    key = storm_event_key(42, member, datetime(2026, 12, 11, tzinfo=UTC))
    assert key == "storm:42:thunderstorm:2026-12-11"


@pytest.mark.parametrize("starts_at", ["2026-12-11T14:00:00Z", date(2026, 12, 11), None])
def test_storm_event_key_requires_datetime(starts_at: Any) -> None:
    with pytest.raises(ValueError, match="timezone-aware datetime"):
        storm_event_key(42, "thunderstorm", starts_at)


@pytest.mark.parametrize("event_type", [["thunderstorm"], None, 1])
def test_storm_event_key_rejects_non_string_event_type(event_type: Any) -> None:
    with pytest.raises(ValueError, match="Unknown storm event type"):
        storm_event_key(42, event_type, datetime(2026, 12, 11, tzinfo=UTC))


def test_storm_event_key_fits_event_key_column() -> None:
    key = storm_event_key(2**31 - 1, "heavy_precipitation", datetime(2026, 12, 11, tzinfo=UTC))
    assert len(key) <= 200


def test_storm_event_key_rejects_naive_datetime() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        storm_event_key(42, "thunderstorm", datetime(2026, 12, 11, 14, 0))


@pytest.mark.parametrize("event_type", ["storm", "Thunderstorm", "", "strong-wind"])
def test_storm_event_key_rejects_unknown_event_type(event_type: str) -> None:
    with pytest.raises(ValueError, match="Unknown storm event type"):
        storm_event_key(42, event_type, datetime(2026, 12, 11, tzinfo=UTC))


@pytest.mark.parametrize("trail_id", [0, -1, False])
def test_storm_event_key_rejects_invalid_trail_id(trail_id: Any) -> None:
    with pytest.raises(ValueError, match="trail_id must be a positive integer"):
        storm_event_key(trail_id, "thunderstorm", datetime(2026, 12, 11, tzinfo=UTC))
