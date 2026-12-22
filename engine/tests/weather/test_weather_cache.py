"""Cache keys: coordinates rounded to two decimals, so trails with the same peak share one entry (REQ-38)."""

import pytest

from app.weather.cache import fresh_key, location, round_coordinate, stale_key


def test_two_trails_of_one_peak_share_a_key() -> None:
    # T-1.10 acceptance: 43.3851/22.6829 and 43.3899/22.6801 -> weather:current:43.39:22.68
    assert fresh_key(*location(43.3851, 22.6829)) == "weather:current:43.39:22.68"
    assert fresh_key(*location(43.3899, 22.6801)) == "weather:current:43.39:22.68"
    assert stale_key(*location(43.3851, 22.6829)) == "weather:stale:43.39:22.68"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (43.385, "43.39"),  # half up in decimal; binary float rounding would give 43.38
        (43.3849, "43.38"),
        (-21.125, "-21.13"),
        (-0.001, "0.00"),  # never "-0.00"
        (0.0, "0.00"),
        (90.0, "90.00"),
        (-180.0, "-180.00"),
        (1e-05, "0.00"),
    ],
)
def test_rounding(value: float, expected: str) -> None:
    assert round_coordinate(value) == expected
