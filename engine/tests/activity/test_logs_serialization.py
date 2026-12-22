"""The log object and the event payload, without a database (api/activity.md, websocket-events.md §5.3)."""

import json
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal

from app.activity.schemas import serialize_log, trail_log_created_payload
from app.activity.types import LogEntry, WeatherCondition

ENTRY = LogEntry(
    id=311,
    trail_id=42,
    trail_name="Stara planina – uspon na Midžor",
    user_id=8,
    user_first_name="Ana",
    user_last_name="Jović",
    traversed_on=date(2026, 12, 9),
    duration_min=245,
    distance_km=Decimal("14.20"),
    weather_condition=WeatherCondition.SNOW,
    image_url=None,
    created_at=datetime(2026, 12, 10, 12, 0, 0, 123456, tzinfo=timezone(timedelta(hours=1))),
    updated_at=datetime(2026, 12, 11, 8, 30, tzinfo=UTC),
)


def test_the_log_object_is_exactly_the_contract() -> None:
    assert serialize_log(ENTRY) == {
        "id": 311,
        "trail": {"id": 42, "name": "Stara planina – uspon na Midžor"},
        "user": {"id": 8, "first_name": "Ana", "last_name": "Jović"},
        "traversed_on": "2026-12-09",
        "duration_min": 245,
        "distance_km": 14.2,
        "weather_condition": "snow",
        "image_url": None,
        "created_at": "2026-12-10T11:00:00Z",  # converted to UTC, no fractions
        "updated_at": "2026-12-11T08:30:00Z",
    }


def test_the_distance_is_a_json_number_and_the_whole_object_is_serialisable() -> None:
    serialised = json.loads(json.dumps(serialize_log(ENTRY)))
    assert isinstance(serialised["distance_km"], float)
    assert "email" not in serialised["user"]


def test_the_event_payload_is_exactly_the_contract() -> None:
    payload = trail_log_created_payload(ENTRY, is_new_record=True)
    assert payload == {
        "trail_id": 42,
        "log": {
            "id": 311,
            "user": {"id": 8, "first_name": "Ana", "last_name": "Jović"},
            "traversed_on": "2026-12-09",
            "duration_min": 245,
            "distance_km": 14.2,
            "weather_condition": "snow",
            "image_url": None,
            "created_at": "2026-12-10T11:00:00Z",
        },
        "is_new_record": True,
        "occurred_at": "2026-12-10T11:00:00Z",
    }
    json.dumps(payload)
