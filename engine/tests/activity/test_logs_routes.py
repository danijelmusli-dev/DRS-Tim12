"""Traversal log endpoints against a real PostgreSQL and Redis (REQ-28 – REQ-31; T-2.10)."""

import io
import threading
from datetime import date, timedelta
from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import event, func

from app.activity import services
from app.activity.models import TrailLog
from app.extensions import db
from app.notifications.models import Notification
from app.trails.models import Trail
from app.uploads.models import Image
from app.uploads.services import upload_image
from app.users.models import User
from tests.activity.conftest import Headers, log_body, user_id_of
from tests.auth.conftest import bearer, log_in
from tests.trails.conftest import JPEG, PNG
from tests.uploads.conftest import WEBP

pytestmark = pytest.mark.integration

ANA = "ana@example.com"
BOJAN = "bojan@example.com"
AUTHOR = "author@example.com"
FIVE_MB = 5 * 1024 * 1024


def _multipart(body: dict[str, Any], image: bytes | None = None, name: str = "photo.png") -> dict[str, Any]:
    data: dict[str, Any] = {key: str(value) for key, value in body.items()}
    if image is not None:
        data["image"] = (io.BytesIO(image), name)
    return {"data": data, "content_type": "multipart/form-data"}


def _post(client: FlaskClient, headers: dict[str, str], trail_id: int, body: dict[str, Any] | None = None) -> Any:
    return client.post(f"/api/trails/{trail_id}/logs", json=body or log_body(), headers=headers)


def _post_with_image(
    client: FlaskClient, headers: dict[str, str], trail_id: int, image: bytes = JPEG, **overrides: Any
) -> Any:
    return client.post(
        f"/api/trails/{trail_id}/logs", headers=headers, **_multipart(log_body(**overrides), image, "a.jpg")
    )


def _created(client: FlaskClient, headers: dict[str, str], trail_id: int, **overrides: Any) -> dict[str, Any]:
    response = _post(client, headers, trail_id, log_body(**overrides))
    assert response.status_code == 201, response.get_json()
    data: dict[str, Any] = response.get_json()["data"]
    return data


def _second_trail(client: FlaskClient, headers_for: Headers, trail_body: dict[str, Any]) -> int:
    headers = bearer(log_in(client, AUTHOR))  # the author exists already: the trail_id fixture published a trail
    response = client.post("/api/trails", json={**trail_body, "name": "Drugi"}, headers=headers)
    second: int = response.get_json()["data"]["id"]
    return second


def _count(source: Any) -> int:
    return db.session.scalar(db.select(func.count()).select_from(source)) or 0


# ----- access -----


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("post", "/api/trails/1/logs"),
        ("get", "/api/trails/1/logs"),
        ("get", "/api/trails/1/record"),
        ("get", "/api/logs/me"),
        ("get", "/api/logs/1"),
        ("patch", "/api/logs/1"),
        ("delete", "/api/logs/1"),
    ],
)
def test_every_endpoint_needs_a_token(client: FlaskClient, method: str, url: str) -> None:
    response = getattr(client, method)(url)
    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.parametrize("role", ["hiker", "author", "admin"])
def test_every_role_can_log_a_traversal(client: FlaskClient, headers_for: Headers, trail_id: int, role: str) -> None:
    headers = headers_for(role, f"{role}-log@example.com")
    assert _post(client, headers, trail_id).status_code == 201


# ----- create -----


def test_create_returns_the_log_object_and_whether_it_is_a_record(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)
    response = _post(client, headers, trail_id)
    assert response.status_code == 201
    body = response.get_json()
    assert body["meta"] == {"is_new_record": True}  # the first log of a trail is its record
    log = body["data"]
    assert set(log) == {
        "id",
        "trail",
        "user",
        "traversed_on",
        "duration_min",
        "distance_km",
        "weather_condition",
        "image_url",
        "created_at",
        "updated_at",
    }
    assert log["trail"] == {"id": trail_id, "name": "Uspon na Midžor"}
    assert log["user"] == {"id": user_id_of(ANA), "first_name": "Marko", "last_name": "Marković"}  # no email
    assert (log["duration_min"], log["distance_km"], log["weather_condition"]) == (245, 14.2, "snow")
    assert isinstance(log["distance_km"], float)
    assert log["image_url"] is None
    assert log["created_at"].endswith("Z")
    assert len(log["created_at"]) == len("2026-12-10T11:00:00Z")


@pytest.mark.parametrize(
    "overrides",
    [
        {"weather_condition": "vetar"},
        {"distance_km": 0},
        {"distance_km": -3},
        {"distance_km": 1000.01},
        {"distance_km": 1.234},
        {"traversed_on": (date.today() + timedelta(days=5)).isoformat()},  # noqa: DTZ011
        {"traversed_on": "09.12.2026"},
        {"duration_hours": 0, "duration_minutes": 0},
        {"duration_hours": 169, "duration_minutes": 0},
        {"duration_hours": 1, "duration_minutes": 60},
        {"duration_hours": 1.5},
        {"user_id": 1},
        {"trail_id": 2},
        {"image_url": "/api/images/1"},
        {"is_new_record": True},
        {"image": "not-a-file"},
    ],
)
def test_invalid_input_is_422_and_stores_nothing(
    client: FlaskClient, headers_for: Headers, trail_id: int, overrides: dict[str, Any]
) -> None:
    response = _post(client, headers_for("hiker", ANA), trail_id, log_body(**overrides))
    assert response.status_code == 422
    assert response.get_json()["error"]["code"] == "VALIDATION_ERROR"
    assert _count(TrailLog) == 0


def test_hours_without_minutes_and_missing_fields_are_422(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)
    body = log_body()
    del body["duration_minutes"]
    assert _post(client, headers, trail_id, body).status_code == 422
    assert _post(client, headers, trail_id, {"weather_condition": "snow"}).status_code == 422


def test_the_limits_are_accepted(client: FlaskClient, headers_for: Headers, trail_id: int) -> None:
    headers = headers_for("hiker", ANA)
    shortest = _created(client, headers, trail_id, duration_hours=0, duration_minutes=1, distance_km=0.01)
    longest = _created(client, headers, trail_id, duration_hours=168, duration_minutes=0, distance_km=1000)
    assert (shortest["duration_min"], longest["duration_min"]) == (1, 10080)
    tomorrow = (date.today() + timedelta(days=1)).isoformat()  # noqa: DTZ011
    assert _post(client, headers, trail_id, log_body(traversed_on=tomorrow)).status_code == 201


def test_a_missing_trail_is_404_before_the_input_is_checked(client: FlaskClient, headers_for: Headers) -> None:
    headers = headers_for("hiker", ANA)
    assert _post(client, headers, 999_999, {"weather_condition": "vetar"}).status_code == 404
    assert _post(client, headers, 2**31, log_body()).status_code == 404
    assert _post(client, headers, 2**31 - 1, log_body()).status_code == 404


@pytest.mark.parametrize("raw", ["{broken", "[1, 2]", '"text"', "null"])
def test_a_body_that_is_not_a_json_object_is_400(
    client: FlaskClient, headers_for: Headers, trail_id: int, raw: str
) -> None:
    response = client.post(
        f"/api/trails/{trail_id}/logs",
        data=raw,
        content_type="application/json",
        headers=headers_for("hiker", ANA),
    )
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "BAD_REQUEST"


# ----- images on create -----


@pytest.mark.parametrize("image", [JPEG, PNG, WEBP])
def test_a_log_with_an_image(client: FlaskClient, headers_for: Headers, trail_id: int, image: bytes) -> None:
    headers = headers_for("hiker", ANA)
    response = _post_with_image(client, headers, trail_id, image)
    assert response.status_code == 201, response.get_json()
    url = response.get_json()["data"]["image_url"]
    assert url.startswith("/api/images/")
    assert client.get(url, headers=headers).status_code == 200
    assert _count(Image) == 1


def test_multipart_without_an_image_or_with_an_empty_file_field_means_no_image(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)
    plain = client.post(f"/api/trails/{trail_id}/logs", headers=headers, **_multipart(log_body()))
    assert plain.status_code == 201
    assert plain.get_json()["data"]["image_url"] is None
    empty_part = _multipart(log_body())
    empty_part["data"]["image"] = (io.BytesIO(b""), "")
    assert client.post(f"/api/trails/{trail_id}/logs", headers=headers, **empty_part).status_code == 201
    assert _count(Image) == 0


def test_an_empty_text_field_named_image_is_refused_unlike_an_empty_file_part(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)
    body = _multipart(log_body())
    body["data"]["image"] = ""  # a text field, not a file part
    assert client.post(f"/api/trails/{trail_id}/logs", headers=headers, **body).status_code == 422
    assert _count(TrailLog) == 0


@pytest.mark.parametrize(
    ("data", "status"),
    [
        (b"just text, not an image", 415),
        (b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 16, 415),
        (b"\xff\xd8\xff\xe0" + b"\x00" * (FIVE_MB + 1), 413),
    ],
)
def test_a_bad_image_fails_the_request_and_stores_nothing(
    client: FlaskClient, headers_for: Headers, trail_id: int, data: bytes, status: int
) -> None:
    response = _post_with_image(client, headers_for("hiker", ANA), trail_id, data)  # named .jpg, a fake extension
    assert response.status_code == status
    assert (_count(TrailLog), _count(Image)) == (0, 0)


def test_an_image_with_an_invalid_field_is_never_stored(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    response = _post_with_image(client, headers_for("hiker", ANA), trail_id, JPEG, distance_km=0)
    assert response.status_code == 422
    assert _count(Image) == 0


def test_a_field_sent_twice_or_as_field_and_file_is_not_ignored(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)
    twice = _multipart(log_body())
    twice["data"]["weather_condition"] = ["snow", "rain"]
    assert client.post(f"/api/trails/{trail_id}/logs", headers=headers, **twice).status_code == 422
    both = _multipart(log_body(), JPEG, "a.jpg")
    both["data"]["image"] = [both["data"]["image"], "text"]
    assert client.post(f"/api/trails/{trail_id}/logs", headers=headers, **both).status_code == 422
    unknown = _multipart(log_body(user_id=1))
    assert client.post(f"/api/trails/{trail_id}/logs", headers=headers, **unknown).status_code == 422
    assert (_count(TrailLog), _count(Image)) == (0, 0)


def test_no_orphan_image_when_the_trail_is_deleted_while_the_request_runs(
    client: FlaskClient, headers_for: Headers, trail_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = upload_image

    def upload_then_delete_trail(*args: Any, **kwargs: Any) -> str:
        url = original(*args, **kwargs)
        db.session.execute(db.delete(Trail).where(Trail.id == trail_id))  # another request was faster
        db.session.commit()
        return url

    monkeypatch.setattr(services, "upload_image", upload_then_delete_trail)
    response = _post_with_image(client, headers_for("hiker", ANA), trail_id)
    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "NOT_FOUND"
    assert (_count(TrailLog), _count(Image)) == (0, 0)


def test_an_account_deleted_while_the_request_runs_is_401_not_500(
    client: FlaskClient, headers_for: Headers, trail_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = headers_for("hiker", ANA)
    ana = user_id_of(ANA)
    original = upload_image

    def delete_user_first(*args: Any, **kwargs: Any) -> str:
        db.session.execute(db.delete(User).where(User.id == ana))
        db.session.commit()
        return original(*args, **kwargs)

    monkeypatch.setattr(services, "upload_image", delete_user_first)
    assert _post_with_image(client, headers, trail_id).status_code == 401
    assert _count(TrailLog) == 0


def test_an_integrity_error_that_is_not_a_vanished_parent_is_not_disguised_as_401_or_404(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)
    db.session.execute(db.text("ALTER TABLE trail_logs ADD CONSTRAINT never_snow CHECK (weather_condition <> 'snow')"))
    db.session.commit()
    response = _post_with_image(client, headers, trail_id)  # weather "snow" now violates a CHECK constraint
    assert response.status_code == 500
    assert response.get_json()["error"]["code"] == "INTERNAL_ERROR"
    assert (_count(TrailLog), _count(Image)) == (0, 0)


def test_a_failed_insert_discards_the_new_image(
    client: FlaskClient, headers_for: Headers, trail_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = headers_for("hiker", ANA)

    def broken_refresh(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("database trouble")

    monkeypatch.setattr(db.session, "refresh", broken_refresh)
    response = _post_with_image(client, headers, trail_id)
    monkeypatch.undo()
    assert response.status_code == 500
    assert (_count(TrailLog), _count(Image)) == (0, 0)


# ----- list of a trail -----


def test_a_trail_lists_its_logs_newest_first_by_date_then_id(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)
    old = _created(client, headers, trail_id, traversed_on="2026-01-01")["id"]
    same_day_first = _created(client, headers, trail_id, traversed_on="2026-02-01")["id"]
    same_day_second = _created(client, headers, trail_id, traversed_on="2026-02-01")["id"]
    response = client.get(f"/api/trails/{trail_id}/logs", headers=headers)
    assert response.status_code == 200
    assert [log["id"] for log in response.get_json()["data"]] == [same_day_second, same_day_first, old]
    assert response.get_json()["meta"] == {"page": 1, "per_page": 20, "total": 3, "pages": 1}


def test_a_trail_list_is_paginated_and_other_trails_do_not_leak_in(
    client: FlaskClient, headers_for: Headers, trail_id: int, trail_body: dict[str, Any]
) -> None:
    headers = headers_for("hiker", ANA)
    other_trail = _second_trail(client, headers_for, trail_body)
    for _ in range(3):
        _created(client, headers, trail_id)
    _created(client, headers, other_trail)
    page = client.get(f"/api/trails/{trail_id}/logs?page=2&per_page=2", headers=headers).get_json()
    assert len(page["data"]) == 1
    assert page["meta"] == {"page": 2, "per_page": 2, "total": 3, "pages": 2}
    assert client.get(f"/api/trails/{trail_id}/logs?page=9", headers=headers).get_json()["data"] == []


def test_an_empty_trail_has_an_empty_list_and_bad_requests_are_refused(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)
    assert client.get(f"/api/trails/{trail_id}/logs", headers=headers).get_json() == {
        "data": [],
        "meta": {"page": 1, "per_page": 20, "total": 0, "pages": 0},
    }
    assert client.get("/api/trails/999999/logs", headers=headers).status_code == 404
    assert client.get(f"/api/trails/{2**31}/logs", headers=headers).status_code == 404
    assert client.get(f"/api/trails/{trail_id}/logs?per_page=101", headers=headers).status_code == 422


def test_the_number_of_queries_does_not_grow_with_the_number_of_logs(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)
    other = headers_for("hiker", BOJAN)

    def queries(url: str) -> int:
        seen: list[str] = []

        def record(_conn: Any, _cursor: Any, statement: str, *_rest: Any) -> None:
            seen.append(statement)

        event.listen(db.engine, "before_cursor_execute", record)
        try:
            assert client.get(url, headers=headers).status_code == 200
        finally:
            event.remove(db.engine, "before_cursor_execute", record)
        return len([s for s in seen if "trail_logs" in s or "FROM trails" in s or "FROM users" in s])

    _created(client, headers, trail_id)
    _created(client, other, trail_id)
    few = (queries(f"/api/trails/{trail_id}/logs"), queries("/api/logs/me"))
    for _ in range(8):
        _created(client, headers, trail_id)
        _created(client, other, trail_id)
    assert (queries(f"/api/trails/{trail_id}/logs"), queries("/api/logs/me")) == few


# ----- record -----


def test_a_trail_without_logs_has_no_record(client: FlaskClient, headers_for: Headers, trail_id: int) -> None:
    headers = headers_for("hiker", ANA)
    response = client.get(f"/api/trails/{trail_id}/record", headers=headers)
    assert response.status_code == 200
    assert response.get_json() == {"data": None}
    assert client.get("/api/trails/999999/record", headers=headers).status_code == 404


def test_the_record_is_the_fastest_log_of_anyone(client: FlaskClient, headers_for: Headers, trail_id: int) -> None:
    ana, bojan = headers_for("hiker", ANA), headers_for("hiker", BOJAN)
    slow = _post(client, ana, trail_id, log_body(duration_hours=5, duration_minutes=0))
    assert slow.get_json()["meta"]["is_new_record"] is True
    fast = _post(client, bojan, trail_id, log_body(duration_hours=3, duration_minutes=30))
    assert fast.get_json()["meta"]["is_new_record"] is True
    slower = _post(client, ana, trail_id, log_body(duration_hours=4, duration_minutes=0))
    assert slower.get_json()["meta"]["is_new_record"] is False
    record = client.get(f"/api/trails/{trail_id}/record", headers=ana).get_json()["data"]
    assert record["id"] == fast.get_json()["data"]["id"]
    assert record["user"]["id"] == user_id_of(BOJAN)


def test_ties_go_to_the_earlier_date_then_to_the_smaller_id(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)

    def post(day: str) -> Any:
        return _post(client, headers, trail_id, log_body(traversed_on=day, duration_hours=2, duration_minutes=0))

    assert post("2026-03-10").get_json()["meta"]["is_new_record"] is True
    assert post("2026-03-11").get_json()["meta"]["is_new_record"] is False  # same time, later date
    earlier = post("2026-03-09")
    assert earlier.get_json()["meta"]["is_new_record"] is True  # same time, earlier date wins
    assert post("2026-03-09").get_json()["meta"]["is_new_record"] is False  # same time and date: smaller id wins
    record = client.get(f"/api/trails/{trail_id}/record", headers=headers).get_json()["data"]
    assert record["id"] == earlier.get_json()["data"]["id"]


def test_the_record_moves_when_the_fastest_log_is_deleted_or_made_slower(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)
    ids = {
        minutes: _created(client, headers, trail_id, duration_hours=1, duration_minutes=minutes)["id"]
        for minutes in (10, 20, 30)
    }

    def record_id() -> int | None:
        data = client.get(f"/api/trails/{trail_id}/record", headers=headers).get_json()["data"]
        return None if data is None else int(data["id"])

    assert record_id() == ids[10]
    client.patch(f"/api/logs/{ids[10]}", json={"duration_hours": 2, "duration_minutes": 0}, headers=headers)
    assert record_id() == ids[20]
    assert client.delete(f"/api/logs/{ids[20]}", headers=headers).status_code == 204
    assert record_id() == ids[30]
    client.delete(f"/api/logs/{ids[30]}", headers=headers)
    client.delete(f"/api/logs/{ids[10]}", headers=headers)
    assert record_id() is None


# ----- my logs and one log -----


def test_my_logs_are_only_mine_newest_first_and_can_be_filtered_by_trail(
    client: FlaskClient, headers_for: Headers, trail_id: int, trail_body: dict[str, Any]
) -> None:
    ana, bojan = headers_for("hiker", ANA), headers_for("hiker", BOJAN)
    second_trail = _second_trail(client, headers_for, trail_body)
    older = _created(client, ana, trail_id, traversed_on="2026-01-01")["id"]
    newer = _created(client, ana, second_trail, traversed_on="2026-02-01")["id"]
    _created(client, bojan, trail_id)
    everything = client.get("/api/logs/me", headers=ana).get_json()
    assert [log["id"] for log in everything["data"]] == [newer, older]
    assert everything["meta"]["total"] == 2
    one_trail = client.get(f"/api/logs/me?trail_id={trail_id}", headers=ana).get_json()
    assert [log["id"] for log in one_trail["data"]] == [older]
    assert client.get("/api/logs/me?trail_id=999999", headers=ana).get_json()["data"] == []
    assert client.get("/api/logs/me", headers=headers_for("hiker", "nobody@example.com")).get_json()["data"] == []


@pytest.mark.parametrize("value", ["abc", "0", "-1", "1.5", "", "2147483648", "٣"])
def test_an_invalid_trail_filter_is_422(client: FlaskClient, headers_for: Headers, value: str) -> None:
    response = client.get(f"/api/logs/me?trail_id={value}", headers=headers_for("hiker", ANA))
    assert response.status_code == 422
    assert "trail_id" in response.get_json()["error"]["details"]


def test_any_logged_in_user_reads_a_log_and_a_missing_one_is_404(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    log_id = _created(client, headers_for("hiker", ANA), trail_id)["id"]
    reader = headers_for("hiker", BOJAN)
    assert client.get(f"/api/logs/{log_id}", headers=reader).get_json()["data"]["id"] == log_id
    assert client.get("/api/logs/999999", headers=reader).status_code == 404
    assert client.get(f"/api/logs/{2**31}", headers=reader).status_code == 404
    assert client.get("/api/logs/abc", headers=reader).status_code == 404


# ----- update -----


def test_the_owner_changes_some_fields_and_updated_at_moves(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)
    created = _created(client, headers, trail_id)
    response = client.patch(
        f"/api/logs/{created['id']}",
        json={"weather_condition": "rain", "duration_hours": 2, "duration_minutes": 30},
        headers=headers,
    )
    assert response.status_code == 200
    log = response.get_json()["data"]
    assert (log["weather_condition"], log["duration_min"], log["distance_km"]) == ("rain", 150, 14.2)
    assert log["created_at"] == created["created_at"]
    assert log["user"] == created["user"]
    assert log["trail"] == created["trail"]
    row = db.session.get_one(TrailLog, created["id"])
    db.session.refresh(row)
    assert row.updated_at > row.created_at


@pytest.mark.parametrize(
    "body",
    [
        {"weather_condition": "vetar"},
        {"distance_km": 0},
        {"duration_hours": 1},
        {"duration_hours": 0, "duration_minutes": 0},
        {"traversed_on": "2999-01-01"},
        {"user_id": 3},
        {"trail_id": 3},
        {"image_url": "/api/images/1"},
        {"image": "x"},
    ],
)
def test_an_invalid_update_is_422_and_changes_nothing(
    client: FlaskClient, headers_for: Headers, trail_id: int, body: dict[str, Any]
) -> None:
    headers = headers_for("hiker", ANA)
    created = _created(client, headers, trail_id)
    assert client.patch(f"/api/logs/{created['id']}", json=body, headers=headers).status_code == 422
    assert client.get(f"/api/logs/{created['id']}", headers=headers).get_json()["data"] == created


def test_an_empty_update_is_422_not_a_silent_no_op(client: FlaskClient, headers_for: Headers, trail_id: int) -> None:
    headers = headers_for("hiker", ANA)
    log_id = _created(client, headers, trail_id)["id"]
    for body in ({}, {"remove_image": False}):
        response = client.patch(f"/api/logs/{log_id}", json=body, headers=headers)
        assert response.status_code == 422
        assert "_schema" in response.get_json()["error"]["details"]


def test_an_update_that_is_not_a_json_object_is_400(client: FlaskClient, headers_for: Headers, trail_id: int) -> None:
    headers = headers_for("hiker", ANA)
    log_id = _created(client, headers, trail_id)["id"]
    for raw in ("{broken", "[]"):
        response = client.patch(f"/api/logs/{log_id}", data=raw, content_type="application/json", headers=headers)
        assert response.status_code == 400


@pytest.mark.parametrize("intruder", ["hiker", "admin"])
def test_nobody_else_changes_or_deletes_a_log_not_even_an_admin(
    client: FlaskClient, headers_for: Headers, trail_id: int, intruder: str
) -> None:
    owner = headers_for("hiker", ANA)
    other = headers_for(intruder, f"{intruder}-x@example.com")
    created = _post_with_image(client, owner, trail_id).get_json()["data"]
    before = db.session.get_one(TrailLog, created["id"]).image_url
    patch = client.patch(f"/api/logs/{created['id']}", json={"weather_condition": "fog"}, headers=other)
    assert patch.status_code == 403
    assert patch.get_json()["error"]["code"] == "FORBIDDEN"
    with_image = client.patch(f"/api/logs/{created['id']}", headers=other, **_multipart({}, PNG, "b.png"))
    assert with_image.status_code == 403
    assert client.patch(f"/api/logs/{created['id']}", json={"remove_image": True}, headers=other).status_code == 403
    assert client.delete(f"/api/logs/{created['id']}", headers=other).status_code == 403
    assert client.get(f"/api/logs/{created['id']}", headers=owner).get_json()["data"] == created
    assert db.session.get_one(TrailLog, created["id"]).image_url == before
    assert _count(Image) == 1


def test_404_comes_before_403_and_403_before_the_input_is_checked(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    owner = headers_for("hiker", ANA)
    other = headers_for("hiker", BOJAN)
    log_id = _created(client, owner, trail_id)["id"]
    assert client.patch("/api/logs/999999", json={"weather_condition": "vetar"}, headers=other).status_code == 404
    assert client.patch(f"/api/logs/{log_id}", json={"weather_condition": "vetar"}, headers=other).status_code == 403
    broken = client.patch(f"/api/logs/{log_id}", data="{broken", content_type="application/json", headers=other)
    assert broken.status_code == 403
    assert client.delete("/api/logs/999999", headers=owner).status_code == 404
    assert client.patch(f"/api/logs/{2**31}", json={"weather_condition": "fog"}, headers=owner).status_code == 404


def test_replacing_and_removing_the_image_deletes_the_old_one(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)
    created = _post_with_image(client, headers, trail_id)
    log_id = created.get_json()["data"]["id"]
    first = created.get_json()["data"]["image_url"]
    replaced = client.patch(f"/api/logs/{log_id}", headers=headers, **_multipart({}, PNG, "b.png"))
    assert replaced.status_code == 200
    second = replaced.get_json()["data"]["image_url"]
    assert second not in (None, first)
    assert client.get(first, headers=headers).status_code == 404
    assert client.get(second, headers=headers).status_code == 200
    assert _count(Image) == 1
    removed = client.patch(f"/api/logs/{log_id}", json={"remove_image": True}, headers=headers)
    assert removed.get_json()["data"]["image_url"] is None
    assert _count(Image) == 0
    assert client.patch(f"/api/logs/{log_id}", json={"remove_image": True}, headers=headers).status_code == 200


def test_a_new_image_together_with_remove_image_is_contradictory(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)
    log_id = _created(client, headers, trail_id)["id"]
    response = client.patch(
        f"/api/logs/{log_id}", headers=headers, **_multipart({"remove_image": "true"}, PNG, "b.png")
    )
    assert response.status_code == 422
    assert _count(Image) == 0


def test_a_bad_image_on_update_leaves_the_log_and_its_image_as_they_were(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)
    data = _post_with_image(client, headers, trail_id).get_json()["data"]
    bad = client.patch(
        f"/api/logs/{data['id']}", headers=headers, **_multipart({"weather_condition": "fog"}, b"text", "x.jpg")
    )
    assert bad.status_code == 415
    assert client.get(f"/api/logs/{data['id']}", headers=headers).get_json()["data"] == data
    assert _count(Image) == 1


def test_a_new_image_is_discarded_when_the_log_is_deleted_while_the_request_runs(
    client: FlaskClient, headers_for: Headers, trail_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = headers_for("hiker", ANA)
    log_id = _created(client, headers, trail_id)["id"]
    original = upload_image

    def upload_then_delete_log(*args: Any, **kwargs: Any) -> str:
        url = original(*args, **kwargs)
        db.session.execute(db.delete(TrailLog).where(TrailLog.id == log_id))
        db.session.commit()
        return url

    monkeypatch.setattr(services, "upload_image", upload_then_delete_log)
    assert client.patch(f"/api/logs/{log_id}", headers=headers, **_multipart({}, PNG, "b.png")).status_code == 404
    assert _count(Image) == 0


def test_two_parallel_updates_with_images_leave_one_image_and_no_orphan(
    logs_db: Flask, client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)
    log_id = _post_with_image(client, headers, trail_id).get_json()["data"]["id"]
    barrier = threading.Barrier(2)
    statuses: list[int] = []

    def update(image: bytes) -> None:
        with logs_db.app_context():
            barrier.wait()
            response = logs_db.test_client().patch(
                f"/api/logs/{log_id}", headers=headers, **_multipart({}, image, "x.png")
            )
            statuses.append(response.status_code)

    threads = [threading.Thread(target=update, args=(image,)) for image in (PNG, WEBP)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert statuses == [200, 200]
    db.session.expire_all()
    final = db.session.get_one(TrailLog, log_id).image_url
    stored = [f"/api/images/{image_id}" for image_id in db.session.scalars(db.select(Image.id))]
    assert stored == [final]  # the used image exists, nothing else is left


def test_a_failing_image_cleanup_does_not_fail_the_request(
    client: FlaskClient, headers_for: Headers, trail_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = headers_for("hiker", ANA)
    log_id = _post_with_image(client, headers, trail_id).get_json()["data"]["id"]

    def broken(_url: str) -> None:
        raise RuntimeError("storage down")

    monkeypatch.setattr(services, "delete_image", broken)
    assert client.patch(f"/api/logs/{log_id}", json={"remove_image": True}, headers=headers).status_code == 200
    assert client.delete(f"/api/logs/{log_id}", headers=headers).status_code == 204
    assert _count(TrailLog) == 0


# ----- delete -----


def test_the_owner_deletes_a_log_and_its_image_but_the_notification_stays(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)
    log_id = _post_with_image(client, headers, trail_id).get_json()["data"]["id"]
    db.session.add(
        Notification(
            user_id=user_id_of(ANA),
            type="trail_log",
            trail_id=trail_id,
            log_id=log_id,
            message="Novi zapis",
            event_key=f"trail_log:{log_id}",
        )
    )
    db.session.commit()
    response = client.delete(f"/api/logs/{log_id}", headers=headers)
    assert response.status_code == 204
    assert response.data == b""
    assert client.get(f"/api/logs/{log_id}", headers=headers).status_code == 404
    assert _count(Image) == 0
    db.session.expire_all()
    notification = db.session.scalars(db.select(Notification)).one()
    assert (notification.log_id, notification.message) == (None, "Novi zapis")


# ----- get_trail_log_image_urls -----


def test_image_urls_of_a_trail_cover_only_that_trail_and_skip_logs_without_images(
    client: FlaskClient, headers_for: Headers, trail_id: int, trail_body: dict[str, Any]
) -> None:
    headers = headers_for("hiker", ANA)
    other_trail = _second_trail(client, headers_for, trail_body)
    assert services.get_trail_log_image_urls(trail_id) == []
    _created(client, headers, trail_id)  # a log without an image
    mine = [_post_with_image(client, headers, trail_id).get_json()["data"]["image_url"] for _ in range(2)]
    theirs = _post_with_image(client, headers, other_trail).get_json()["data"]["image_url"]
    assert sorted(services.get_trail_log_image_urls(trail_id)) == sorted(mine)
    assert services.get_trail_log_image_urls(other_trail) == [theirs]
    assert services.get_trail_log_image_urls(999_999) == []


def test_deleting_a_trail_removes_its_logs(client: FlaskClient, headers_for: Headers, trail_id: int) -> None:
    _created(client, headers_for("hiker", ANA), trail_id)
    deleted = client.delete(f"/api/trails/{trail_id}", headers=bearer(log_in(client, AUTHOR)))
    assert deleted.status_code == 204
    assert _count(TrailLog) == 0
