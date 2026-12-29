"""GET /api/trails/{trail_id}/weather (api/weather.md)."""

from collections.abc import Callable
from typing import Any

import pytest
from flask.testing import FlaskClient

from app.extensions import db
from app.infra.redis import get_redis
from app.weather import routes
from tests.weather.conftest import FakeClient

pytestmark = pytest.mark.integration


def _create_trail(client: FlaskClient, headers: dict[str, str], body: dict[str, Any], lat: float, lon: float) -> int:
    response = client.post("/api/trails", json={**body, "peak_lat": lat, "peak_lon": lon}, headers=headers)
    assert response.status_code == 201, response.get_json()
    trail_id: int = response.get_json()["data"]["id"]
    return trail_id


def test_weather_of_a_trail(
    trails_client: FlaskClient,
    headers_for: Callable[..., dict[str, str]],
    trail_body: dict[str, Any],
    fake_api: FakeClient,
) -> None:
    headers = headers_for()
    trail_id = _create_trail(trails_client, headers, trail_body, 43.3851, 22.6829)

    response = trails_client.get(f"/api/trails/{trail_id}/weather", headers=headers)

    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["trail_id"] == trail_id
    assert data["status"] == "ok"
    assert set(data) == {"trail_id", "status", "current", "daily", "fetched_at"}
    assert set(data["current"]) == {
        "temperature_c",
        "wind_speed_kmh",
        "precipitation_mm",
        "visibility_m",
        "weather_code",
    }
    assert len(data["daily"]) == 3


def test_two_trails_of_one_peak_share_the_cache(
    trails_client: FlaskClient,
    headers_for: Callable[..., dict[str, str]],
    trail_body: dict[str, Any],
    fake_api: FakeClient,
) -> None:
    headers = headers_for()
    first = _create_trail(trails_client, headers, trail_body, 43.3851, 22.6829)
    second = _create_trail(trails_client, headers, {**trail_body, "name": "Drugi put na Midžor"}, 43.3899, 22.6801)

    trails_client.get(f"/api/trails/{first}/weather", headers=headers)
    trails_client.get(f"/api/trails/{second}/weather", headers=headers)

    assert get_redis().exists("weather:current:43.39:22.68")
    assert len(fake_api.calls) == 1


def test_api_down_without_backup_is_still_200(
    trails_client: FlaskClient,
    headers_for: Callable[..., dict[str, str]],
    trail_body: dict[str, Any],
    fake_api: FakeClient,
) -> None:
    headers = headers_for()
    trail_id = _create_trail(trails_client, headers, trail_body, 43.3851, 22.6829)
    fake_api.failing = True

    response = trails_client.get(f"/api/trails/{trail_id}/weather", headers=headers)

    assert response.status_code == 200  # REQ-44: the weather API never breaks the trail page
    assert response.get_json()["data"]["status"] == "unavailable"


@pytest.mark.parametrize("trail_id", [999999, 2**31, 2**63])
def test_unknown_trail_is_404(
    trails_client: FlaskClient, headers_for: Callable[..., dict[str, str]], fake_api: FakeClient, trail_id: int
) -> None:
    response = trails_client.get(f"/api/trails/{trail_id}/weather", headers=headers_for())

    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "NOT_FOUND"
    assert fake_api.calls == []


def test_login_required(trails_client: FlaskClient, fake_api: FakeClient) -> None:
    response = trails_client.get("/api/trails/1/weather")

    assert response.status_code == 401
    assert fake_api.calls == []


def test_no_database_transaction_is_open_during_the_weather_call(
    trails_client: FlaskClient,
    headers_for: Callable[..., dict[str, str]],
    trail_body: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = headers_for()
    trail_id = _create_trail(trails_client, headers, trail_body, 43.3851, 22.6829)
    seen: list[bool] = []

    def fake_get_weather(lat: float, lon: float) -> dict[str, Any]:
        seen.append(db.session().in_transaction())
        return {"status": "unavailable", "current": None, "daily": [], "fetched_at": None}

    monkeypatch.setattr(routes, "get_weather", fake_get_weather)

    assert trails_client.get(f"/api/trails/{trail_id}/weather", headers=headers).status_code == 200
    assert seen == [False]
