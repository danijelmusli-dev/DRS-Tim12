"""The text and payload of the trail log notification, without a database (REQ-34; T-2.11)."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from app.activity.notices import ELLIPSIS, format_duration, trail_log_event_key, trail_log_message, trail_log_payload
from app.activity.types import LogEntry, WeatherCondition
from app.notifications.services import MAX_MESSAGE_LENGTH


def _entry(**overrides: object) -> LogEntry:
    values: dict[str, object] = {
        "id": 311,
        "trail_id": 42,
        "trail_name": "Midžor",
        "user_id": 8,
        "user_first_name": "Ana",
        "user_last_name": "Jović",
        "traversed_on": date(2026, 12, 9),
        "duration_min": 245,
        "distance_km": Decimal("14.2"),
        "weather_condition": WeatherCondition.SNOW,
        "image_url": None,
        "created_at": datetime(2026, 12, 10, 11, 0, tzinfo=UTC),
        "updated_at": datetime(2026, 12, 10, 11, 0, tzinfo=UTC),
    }
    values.update(overrides)
    return LogEntry(**values)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("minutes", "text"),
    [(1, "1 min"), (45, "45 min"), (60, "1 h"), (120, "2 h"), (245, "4 h 5 min"), (10080, "168 h")],
)
def test_the_duration_drops_a_zero_part(minutes: int, text: str) -> None:
    assert format_duration(minutes) == text


def test_the_message_names_the_trail_and_the_person_without_assuming_a_gender() -> None:
    assert trail_log_message(_entry()) == "Novi prelazak staze „Midžor“: Ana Jović, 4 h 5 min."


def test_the_longest_allowed_input_fits() -> None:
    entry = _entry(trail_name="Š" * 150, user_first_name="Ž" * 50, user_last_name="Ž" * 50, duration_min=10080)
    message = trail_log_message(entry)
    assert len(message) <= MAX_MESSAGE_LENGTH
    assert "Š" * 150 in message


def test_a_name_longer_than_any_allowed_one_is_cut_instead_of_overflowing() -> None:
    message = trail_log_message(_entry(trail_name="Š" * 2000))
    assert len(message) <= MAX_MESSAGE_LENGTH
    assert ELLIPSIS in message
    assert message.endswith("Ana Jović, 4 h 5 min.")


def test_the_payload_is_exactly_the_documented_shape() -> None:
    assert trail_log_payload(_entry()) == {
        "trail_name": "Midžor",
        "log_id": 311,
        "logged_by": {"id": 8, "first_name": "Ana", "last_name": "Jović"},
        "duration_min": 245,
    }


def test_the_event_key_follows_the_contract() -> None:
    assert trail_log_event_key(311) == "trail_log:311"
