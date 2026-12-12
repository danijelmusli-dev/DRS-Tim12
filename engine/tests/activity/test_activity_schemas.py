"""Log input schemas (api/activity.md "Log input"; REQ-28, REQ-29, REQ-69)."""

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from marshmallow import ValidationError

from app.activity.schemas import LogCreateSchema, LogUpdateSchema, utc_today
from app.activity.types import WeatherCondition

TODAY = date(2026, 12, 12)


class FakeFile:
    """Stands in for werkzeug's FileStorage (only ``filename`` is used by the schema)."""

    def __init__(self, filename: str) -> None:
        self.filename = filename


def _today() -> date:
    return TODAY


_MISSING = object()


def _valid(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "traversed_on": "2026-12-09",
        "duration_hours": 4,
        "duration_minutes": 5,
        "distance_km": 14.2,
        "weather_condition": "snow",
    }
    data.update(overrides)
    return {key: value for key, value in data.items() if value is not _MISSING}


def _create(data: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = LogCreateSchema(today=_today).load(data)
    return result


def _update(data: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = LogUpdateSchema(today=_today).load(data)
    return result


def _errors(load: Any, data: dict[str, Any]) -> dict[str, Any]:
    with pytest.raises(ValidationError) as excinfo:
        load(data)
    errors: dict[str, Any] = excinfo.value.messages  # type: ignore[assignment]
    return errors


# --- create: valid input ------------------------------------------------------------------------------------------


def test_create_returns_duration_min_instead_of_hours_and_minutes() -> None:
    result = _create(_valid())
    assert result == {
        "traversed_on": date(2026, 12, 9),
        "duration_min": 245,
        "distance_km": Decimal("14.2"),
        "weather_condition": WeatherCondition.SNOW,
    }


def test_create_accepts_form_data_strings() -> None:
    result = _create(_valid(duration_hours="2", duration_minutes="0", distance_km="7.25", weather_condition="fog"))
    assert result["duration_min"] == 120
    assert result["distance_km"] == Decimal("7.25")


@pytest.mark.parametrize("condition", ["sunny", "cloudy", "rain", "snow", "fog"])
def test_create_accepts_every_weather_condition(condition: str) -> None:
    assert _create(_valid(weather_condition=condition))["weather_condition"] == condition


def test_create_accepts_image_file() -> None:
    image = FakeFile("summit.jpg")
    assert _create(_valid(image=image))["image"] is image


def test_create_empty_file_part_means_no_image() -> None:
    assert "image" not in _create(_valid(image=FakeFile("")))


@pytest.mark.parametrize("value", ["", "http://example.com/a.jpg", 1, {"filename": "a.jpg"}, object()])
def test_create_rejects_image_that_is_not_a_file(value: Any) -> None:
    assert _errors(_create, _valid(image=value))["image"] == ["Not a valid file."]


def test_create_image_is_optional() -> None:
    assert "image" not in _create(_valid())


# --- create: duration boundaries ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("hours", "minutes", "expected"),
    [(0, 1, 1), (0, 59, 59), (1, 0, 60), (167, 59, 10079), (168, 0, 10080)],
)
def test_duration_boundaries_accepted(hours: int, minutes: int, expected: int) -> None:
    assert _create(_valid(duration_hours=hours, duration_minutes=minutes))["duration_min"] == expected


@pytest.mark.parametrize(
    ("hours", "minutes", "field"),
    [
        (0, 0, "duration_minutes"),  # total 0
        (168, 1, "duration_minutes"),  # hours ok, total 10081
        (169, 0, "duration_hours"),
        (-1, 30, "duration_hours"),
        (1, 60, "duration_minutes"),
        (1, -1, "duration_minutes"),
    ],
)
def test_duration_out_of_range_rejected(hours: int, minutes: int, field: str) -> None:
    assert field in _errors(_create, _valid(duration_hours=hours, duration_minutes=minutes))


@pytest.mark.parametrize(
    "value", [1.5, 2.0, "1.5", "-1", " 2", "", True, "abc", [1], "\u0663", "\uff13", "1_0", "9" * 5000, "0x1"]
)
def test_duration_hours_must_be_whole_number(value: Any) -> None:
    assert _errors(_create, _valid(duration_hours=value))["duration_hours"] == ["Not a valid integer."]


def test_duration_hours_null_rejected() -> None:
    assert "duration_hours" in _errors(_create, _valid(duration_hours=None))


# --- create: distance -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.01, "0.01"),
        ("0.01", "0.01"),
        (1000, "1000.00"),
        ("1000.00", "1000.00"),
        (14.2, "14.20"),
        ("14.20", "14.20"),
        ("1.000", "1.00"),
        (7, "7.00"),
    ],
)
def test_distance_accepted_and_normalised_to_two_places(value: Any, expected: str) -> None:
    result = _create(_valid(distance_km=value))["distance_km"]
    assert isinstance(result, Decimal)
    assert str(result) == expected


@pytest.mark.parametrize(
    "value",
    [0, "0", -1, "-0.01", 1000.01, "1001", 0.001, "14.205", "0.001", "1000." + "0" * 3 + "1", float("nan")],
)
def test_distance_out_of_range_or_too_precise(value: Any) -> None:
    messages = _errors(_create, _valid(distance_km=value))["distance_km"]
    assert messages[0].startswith(("Must be greater than 0", "Must have at most 2 decimal places", "Not a valid"))


@pytest.mark.parametrize(
    "value",
    ["NaN", "Infinity", "-Infinity", "1e2", "1E+2", "1_0", " 14.2 ", "\u0661\u0664", "", True, [1], float("inf")],
)
def test_distance_must_be_plain_number(value: Any) -> None:
    assert _errors(_create, _valid(distance_km=value))["distance_km"] == ["Not a valid number."]


def test_distance_range_message() -> None:
    assert _errors(_create, _valid(distance_km=0))["distance_km"] == ["Must be greater than 0 and at most 1000."]
    assert _errors(_create, _valid(distance_km="1.005"))["distance_km"] == ["Must have at most 2 decimal places."]


# --- create: date ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("value", ["2026-12-12", "2026-12-13", "2000-01-01"])
def test_date_up_to_tomorrow_accepted(value: str) -> None:
    _create(_valid(traversed_on=value))


@pytest.mark.parametrize("value", ["2026-12-14", "2027-01-01", "12.12.2026", "2026-02-30", "", None, 20261212])
def test_date_rejected(value: Any) -> None:
    assert "traversed_on" in _errors(_create, _valid(traversed_on=value))


def test_default_clock_is_utc_today() -> None:
    LogCreateSchema().load(_valid(traversed_on=utc_today().isoformat()))
    with pytest.raises(ValidationError):
        LogCreateSchema().load(_valid(traversed_on=date.fromordinal(utc_today().toordinal() + 2).isoformat()))


def test_future_date_message() -> None:
    assert _errors(_create, _valid(traversed_on="2026-12-14"))["traversed_on"] == [
        "Traversal date cannot be in the future."
    ]


# --- create: other rules --------------------------------------------------------------------------------------------


@pytest.mark.parametrize("value", ["Snow", "hail", "", None, 1])
def test_unknown_weather_condition_rejected(value: Any) -> None:
    assert "weather_condition" in _errors(_create, _valid(weather_condition=value))


@pytest.mark.parametrize(
    "field", ["traversed_on", "duration_hours", "duration_minutes", "distance_km", "weather_condition"]
)
def test_create_requires_field(field: str) -> None:
    assert field in _errors(_create, _valid(**{field: _MISSING}))


def test_create_rejects_unknown_fields() -> None:
    errors = _errors(_create, _valid(user_id=1, duration_min=245))
    assert {"user_id", "duration_min"} <= set(errors)


def test_create_rejects_remove_image() -> None:
    assert "remove_image" in _errors(_create, _valid(remove_image=True))


def test_create_rejects_null_image() -> None:
    assert "image" in _errors(_create, _valid(image=None))


# --- update ---------------------------------------------------------------------------------------------------------


def test_update_accepts_empty_body() -> None:
    assert _update({}) == {}


def test_update_accepts_subset() -> None:
    assert _update({"distance_km": "3.5"}) == {"distance_km": Decimal("3.5")}


def test_update_converts_duration_when_both_parts_sent() -> None:
    assert _update({"duration_hours": "0", "duration_minutes": "45"}) == {"duration_min": 45}


@pytest.mark.parametrize("data", [{"duration_hours": 1}, {"duration_minutes": 30}])
def test_update_requires_both_duration_parts(data: dict[str, Any]) -> None:
    missing = "duration_minutes" if "duration_hours" in data else "duration_hours"
    assert missing in _errors(_update, data)


def test_update_checks_total_duration() -> None:
    assert "duration_minutes" in _errors(_update, {"duration_hours": 0, "duration_minutes": 0})


def test_update_applies_same_field_rules() -> None:
    errors = _errors(_update, {"traversed_on": "2026-12-14", "distance_km": 0, "weather_condition": "hail"})
    assert {"traversed_on", "distance_km", "weather_condition"} <= set(errors)


@pytest.mark.parametrize(("value", "expected"), [(True, True), ("true", True), ("false", False), (False, False)])
def test_update_remove_image(value: Any, expected: bool) -> None:
    assert _update({"remove_image": value}) == {"remove_image": expected}


def test_update_rejects_new_image_together_with_remove_image() -> None:
    assert "remove_image" in _errors(_update, {"image": FakeFile("a.png"), "remove_image": True})


def test_update_allows_new_image_with_remove_image_false() -> None:
    image = FakeFile("a.png")
    assert _update({"image": image, "remove_image": False})["image"] is image


def test_update_empty_file_part_with_remove_image_is_allowed() -> None:
    assert _update({"image": FakeFile(""), "remove_image": "true"}) == {"remove_image": True}


def test_update_cannot_be_made_non_partial() -> None:
    assert LogUpdateSchema(today=_today, partial=False).load({}) == {}
    assert LogUpdateSchema(today=_today).load({}, partial=False) == {}


def test_update_rejects_unknown_fields() -> None:
    assert "trail_id" in _errors(_update, {"trail_id": 3})
