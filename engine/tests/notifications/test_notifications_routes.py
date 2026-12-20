"""Authentication, parameter validation and response shapes of the notification routes, without a database."""

from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

import pytest
from flask.testing import FlaskClient

from app.auth.types import AuthenticatedUser
from app.common.errors import NotFound
from app.notifications import services
from app.notifications.schemas import serialize_notification

ROUTES = [
    ("GET", "/api/notifications"),
    ("GET", "/api/notifications/unread-count"),
    ("PATCH", "/api/notifications/1/read"),
    ("PATCH", "/api/notifications/read-all"),
]
ROW = SimpleNamespace(
    id=9021,
    user_id=7,
    type="storm_alert",
    trail_id=42,
    log_id=None,
    message="Upozorenje",
    payload={"trail_name": "Midžor"},
    event_key="storm:42:thunderstorm:2026-12-11",
    is_read=False,
    read_at=None,
    created_at=datetime(2026, 12, 10, 13, 30, 0, 123456, tzinfo=timezone(timedelta(hours=1))),
)
OBJECT = {
    "id": 9021,
    "type": "storm_alert",
    "trail_id": 42,
    "log_id": None,
    "message": "Upozorenje",
    "payload": {"trail_name": "Midžor"},
    "is_read": False,
    "read_at": None,
    "created_at": "2026-12-10T12:30:00Z",
}


@pytest.fixture
def logged_in(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.auth.decorators.authenticate_request", lambda: AuthenticatedUser(id=7, role="hiker"))
    monkeypatch.setattr(services, "unread_count", lambda user_id: 3)


def test_object_has_exactly_the_contract_fields_in_utc() -> None:
    assert serialize_notification(ROW) == OBJECT
    read = SimpleNamespace(**{**vars(ROW), "is_read": True, "read_at": datetime(2026, 12, 11, tzinfo=UTC)})
    assert serialize_notification(read)["read_at"] == "2026-12-11T00:00:00Z"


@pytest.mark.parametrize(("method", "url"), ROUTES)
def test_every_route_needs_a_token(client: FlaskClient, method: str, url: str) -> None:
    response = client.open(url, method=method)

    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize(
    ("query", "field"),
    [
        ("page=0", "page"),
        ("page=a", "page"),
        ("per_page=101", "per_page"),
        ("per_page=-1", "per_page"),
        ("unread_only=yes", "unread_only"),
        ("unread_only=", "unread_only"),
        ("unread_only=1", "unread_only"),
    ],
)
def test_invalid_query_parameters_are_422(client: FlaskClient, query: str, field: str) -> None:
    response = client.get(f"/api/notifications?{query}")

    assert response.status_code == 422
    assert field in response.get_json()["error"]["details"]


@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize(
    ("query", "unread_only"), [("", False), ("?unread_only=false", False), ("?unread_only=true", True)]
)
def test_list_shape(client: FlaskClient, monkeypatch: pytest.MonkeyPatch, query: str, unread_only: bool) -> None:
    calls: list[tuple[int, int, int, bool]] = []

    def fake_list(user_id: int, params: Any, *, unread_only: bool) -> Any:
        calls.append((user_id, params.page, params.per_page, unread_only))
        return [ROW], {"page": 1, "per_page": 20, "total": 1, "pages": 1}

    monkeypatch.setattr(services, "list_notifications", fake_list)

    response = client.get(f"/api/notifications{query}")

    assert response.status_code == 200
    assert response.get_json() == {
        "data": [OBJECT],
        "meta": {"page": 1, "per_page": 20, "total": 1, "pages": 1, "unread_count": 3},
    }
    assert response.headers["Cache-Control"] == "no-store"
    assert calls == [(7, 1, 20, unread_only)]


@pytest.mark.usefixtures("logged_in")
def test_counter_read_and_read_all_shapes(client: FlaskClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(services, "mark_notification_read", lambda notification_id, user_id: ROW)
    monkeypatch.setattr(services, "mark_all_notifications_read", lambda user_id: 2)

    assert client.get("/api/notifications/unread-count").get_json() == {"data": {"unread_count": 3}}
    assert client.patch("/api/notifications/9021/read").get_json() == {"data": OBJECT, "meta": {"unread_count": 3}}
    assert client.patch("/api/notifications/read-all").get_json() == {"data": {"updated": 2, "unread_count": 3}}


@pytest.mark.usefixtures("logged_in")
def test_id_beyond_the_column_type_is_404(client: FlaskClient) -> None:
    response = client.patch(f"/api/notifications/{10**20}/read")

    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "NOT_FOUND"
    with pytest.raises(NotFound):
        services.mark_notification_read(2**31, 7)
