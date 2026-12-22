"""Following trails and ``get_followed_trails`` against a real PostgreSQL (REQ-33, REQ-45; T-2.11)."""

import threading
from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import func, text

from app.activity import references
from app.activity.models import Follow
from app.activity.services import get_followed_trails
from app.activity.types import FollowedTrail
from app.extensions import db
from app.users.models import User
from tests.activity.conftest import Headers, recorded_statements, user_id_of
from tests.auth.conftest import bearer, log_in

pytestmark = pytest.mark.integration

ANA = "ana@example.com"
BOJAN = "bojan@example.com"
CANA = "cana@example.com"
AUTHOR = "author@example.com"


def _put(client: FlaskClient, headers: dict[str, str], trail_id: int) -> Any:
    return client.put(f"/api/trails/{trail_id}/follow", headers=headers)


def _follows() -> int:
    return db.session.scalar(db.select(func.count()).select_from(Follow)) or 0


def _second_trail(client: FlaskClient, trail_body: dict[str, Any], name: str = "Drugi") -> int:
    response = client.post("/api/trails", json={**trail_body, "name": name}, headers=bearer(log_in(client, AUTHOR)))
    second: int = response.get_json()["data"]["id"]
    return second


# ----- access -----


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("put", "/api/trails/1/follow"),
        ("delete", "/api/trails/1/follow"),
        ("get", "/api/trails/1/follow"),
        ("get", "/api/follows/me"),
    ],
)
def test_every_endpoint_needs_a_token(client: FlaskClient, method: str, url: str) -> None:
    response = getattr(client, method)(url)
    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.parametrize("role", ["hiker", "author", "admin"])
def test_every_role_can_follow(client: FlaskClient, headers_for: Headers, trail_id: int, role: str) -> None:
    response = _put(client, headers_for(role, f"{role}-f@example.com"), trail_id)
    assert response.status_code == 200
    assert response.get_json()["data"] == {"trail_id": trail_id, "is_following": True, "follower_count": 1}


def test_the_author_may_follow_their_own_trail(client: FlaskClient, headers_for: Headers, trail_id: int) -> None:
    response = _put(client, bearer(log_in(client, AUTHOR)), trail_id)  # the author exists: trail_id published a trail
    assert response.status_code == 200
    assert response.get_json()["data"]["is_following"] is True


# ----- follow, unfollow, state -----


def test_following_twice_keeps_one_row_and_the_first_followed_at(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)
    first = _put(client, headers, trail_id)
    created_at = db.session.scalar(db.select(Follow.created_at))
    second = _put(client, headers, trail_id)
    assert (
        first.get_json()
        == second.get_json()
        == {"data": {"trail_id": trail_id, "is_following": True, "follower_count": 1}}
    )
    assert _follows() == 1
    db.session.expire_all()
    assert db.session.scalar(db.select(Follow.created_at)) == created_at


def test_unfollowing_twice_and_without_following_is_fine(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)
    expected = {"data": {"trail_id": trail_id, "is_following": False, "follower_count": 0}}
    assert client.delete(f"/api/trails/{trail_id}/follow", headers=headers).get_json() == expected  # never followed
    _put(client, headers, trail_id)
    assert client.delete(f"/api/trails/{trail_id}/follow", headers=headers).get_json() == expected
    assert client.delete(f"/api/trails/{trail_id}/follow", headers=headers).get_json() == expected
    assert _follows() == 0


def test_the_follower_count_covers_everybody_but_names_nobody(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    ana, bojan, cana = (headers_for("hiker", email) for email in (ANA, BOJAN, CANA))
    for headers in (ana, bojan, cana):
        _put(client, headers, trail_id)
    state = client.get(f"/api/trails/{trail_id}/follow", headers=ana).get_json()["data"]
    assert state == {"trail_id": trail_id, "is_following": True, "follower_count": 3}
    client.delete(f"/api/trails/{trail_id}/follow", headers=bojan)
    assert client.get(f"/api/trails/{trail_id}/follow", headers=bojan).get_json()["data"] == {
        "trail_id": trail_id,
        "is_following": False,
        "follower_count": 2,
    }


def test_the_state_is_per_user(client: FlaskClient, headers_for: Headers, trail_id: int) -> None:
    ana, bojan = headers_for("hiker", ANA), headers_for("hiker", BOJAN)
    _put(client, ana, trail_id)
    assert client.get(f"/api/trails/{trail_id}/follow", headers=bojan).get_json()["data"]["is_following"] is False


def test_parallel_follows_leave_one_row_and_no_error(
    logs_db: Flask, client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    headers = headers_for("hiker", ANA)
    barrier = threading.Barrier(6)
    statuses: list[int] = []

    def put() -> None:
        with logs_db.app_context():
            barrier.wait()
            statuses.append(_put(logs_db.test_client(), headers, trail_id).status_code)

    threads = [threading.Thread(target=put) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert statuses == [200] * 6
    assert _follows() == 1


# ----- missing trail, deleted while the request runs -----


@pytest.mark.parametrize("method", ["put", "delete", "get"])
@pytest.mark.parametrize("missing", [999_999, 2**31, 2**31 - 1])
def test_a_missing_trail_is_404(client: FlaskClient, headers_for: Headers, method: str, missing: int) -> None:
    response = getattr(client, method)(f"/api/trails/{missing}/follow", headers=headers_for("hiker", ANA))
    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "NOT_FOUND"


def test_a_trail_deleted_while_the_request_runs_is_404_not_500(
    client: FlaskClient, headers_for: Headers, trail_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = headers_for("hiker", ANA)
    original = references.ensure_trail_exists

    def check_then_delete(checked_id: int) -> None:
        original(checked_id)
        db.session.execute(text("DELETE FROM trails WHERE id = :id"), {"id": checked_id})  # another request was faster
        db.session.commit()

    monkeypatch.setattr("app.activity.follows.ensure_trail_exists", check_then_delete)
    assert _put(client, headers, trail_id).status_code == 404
    assert _follows() == 0


def test_an_account_deleted_while_the_request_runs_is_401_not_500(
    client: FlaskClient, headers_for: Headers, trail_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = headers_for("hiker", ANA)
    ana = user_id_of(ANA)
    original = references.ensure_trail_exists

    def check_then_delete_user(checked_id: int) -> None:
        original(checked_id)
        db.session.execute(db.delete(User).where(User.id == ana))
        db.session.commit()

    monkeypatch.setattr("app.activity.follows.ensure_trail_exists", check_then_delete_user)
    assert _put(client, headers, trail_id).status_code == 401
    assert _follows() == 0


# ----- GET /api/follows/me -----


def test_my_follows_are_only_mine_newest_first(
    client: FlaskClient, headers_for: Headers, trail_id: int, trail_body: dict[str, Any]
) -> None:
    ana, bojan = headers_for("hiker", ANA), headers_for("hiker", BOJAN)
    second = _second_trail(client, trail_body)
    _put(client, ana, trail_id)
    _put(client, ana, second)
    _put(client, bojan, trail_id)
    response = client.get("/api/follows/me", headers=ana)
    assert response.status_code == 200
    body = response.get_json()
    assert [item["trail"]["id"] for item in body["data"]] == [second, trail_id]
    assert set(body["data"][0]) == {"trail", "followed_at"}
    assert body["data"][0]["trail"] == {"id": second, "name": "Drugi"}
    assert body["data"][0]["followed_at"].endswith("Z")
    assert body["meta"] == {"page": 1, "per_page": 20, "total": 2, "pages": 1}


def test_the_order_is_stable_when_the_follow_times_are_equal(
    client: FlaskClient, headers_for: Headers, trail_id: int, trail_body: dict[str, Any]
) -> None:
    ana = headers_for("hiker", ANA)
    others = [_second_trail(client, trail_body, f"Staza {number}") for number in range(3)]
    for target in (trail_id, *others):
        _put(client, ana, target)
    db.session.execute(text("UPDATE follows SET created_at = '2026-01-01T00:00:00Z'"))
    db.session.commit()
    ids = [item["trail"]["id"] for item in client.get("/api/follows/me", headers=ana).get_json()["data"]]
    assert ids == sorted([trail_id, *others], reverse=True)
    page_two = client.get("/api/follows/me?per_page=2&page=2", headers=ana).get_json()["data"]
    assert [item["trail"]["id"] for item in page_two] == ids[2:]


def test_my_follows_are_paginated_and_empty_for_a_new_user(
    client: FlaskClient, headers_for: Headers, trail_id: int, trail_body: dict[str, Any]
) -> None:
    ana = headers_for("hiker", ANA)
    assert client.get("/api/follows/me", headers=ana).get_json() == {
        "data": [],
        "meta": {"page": 1, "per_page": 20, "total": 0, "pages": 0},
    }
    for target in (
        trail_id,
        _second_trail(client, trail_body, "Staza B"),
        _second_trail(client, trail_body, "Staza C"),
    ):
        _put(client, ana, target)
    page = client.get("/api/follows/me?per_page=2&page=2", headers=ana).get_json()
    assert len(page["data"]) == 1
    assert page["meta"] == {"page": 2, "per_page": 2, "total": 3, "pages": 2}
    assert client.get("/api/follows/me?per_page=101", headers=ana).status_code == 422
    assert client.get("/api/follows/me?page=0", headers=ana).status_code == 422


def test_the_number_of_queries_does_not_grow_with_the_number_of_follows(
    client: FlaskClient, headers_for: Headers, trail_id: int, trail_body: dict[str, Any]
) -> None:
    ana = headers_for("hiker", ANA)
    _put(client, ana, trail_id)

    def queries() -> int:
        with recorded_statements() as seen:
            assert client.get("/api/follows/me", headers=ana).status_code == 200
        return len([statement for statement in seen if "follows" in statement or "FROM trails" in statement])

    few = queries()
    for number in range(6):
        _put(client, ana, _second_trail(client, trail_body, f"Staza {number}"))
    assert queries() == few


# ----- get_followed_trails -----


def test_without_followers_there_is_nothing_to_watch(logs_db: Flask, trail_id: int) -> None:
    assert get_followed_trails() == []


def test_a_trail_with_several_followers_is_one_row_with_the_exact_count(
    client: FlaskClient, headers_for: Headers, trail_id: int, trail_body: dict[str, Any]
) -> None:
    other = _second_trail(client, trail_body, "Bez pratilaca")
    for email in (ANA, BOJAN, CANA):
        _put(client, headers_for("hiker", email), trail_id)
    result = get_followed_trails()
    assert [trail.trail_id for trail in result] == [trail_id]  # the trail nobody follows is not listed
    assert result[0].follower_count == 3
    assert other not in [trail.trail_id for trail in result]


def test_followed_trails_come_ordered_with_plain_types_and_unrounded_coordinates(
    client: FlaskClient, headers_for: Headers, trail_id: int, trail_body: dict[str, Any]
) -> None:
    second = _second_trail(client, trail_body, "Drugi")
    db.session.execute(
        text("UPDATE trails SET peak_lat = 43.396123456, peak_lon = 22.678123456 WHERE id = :id"), {"id": second}
    )
    db.session.commit()
    ana, bojan = headers_for("hiker", ANA), headers_for("hiker", BOJAN)
    _put(client, ana, second)  # followed first, but its id is the larger one
    _put(client, ana, trail_id)
    _put(client, bojan, second)
    result = get_followed_trails()
    assert [trail.trail_id for trail in result] == [trail_id, second]
    assert [trail.follower_count for trail in result] == [1, 2]
    assert result[1] == FollowedTrail(
        trail_id=second, name="Drugi", peak_lat=43.396123456, peak_lon=22.678123456, follower_count=2
    )
    for trail in result:
        assert type(trail.trail_id) is int
        assert type(trail.name) is str
        assert type(trail.peak_lat) is float
        assert type(trail.peak_lon) is float
        assert type(trail.follower_count) is int


def test_followed_trails_are_read_with_one_query_and_returned_as_a_new_list(
    client: FlaskClient, headers_for: Headers, trail_id: int, trail_body: dict[str, Any]
) -> None:
    for number in range(3):
        _put(
            client,
            headers_for("hiker", f"u{number}@example.com"),
            _second_trail(client, trail_body, f"Staza broj {number}"),
        )
    with recorded_statements() as seen:
        first = get_followed_trails()
    assert len(seen) == 1
    first.clear()
    assert len(get_followed_trails()) == 3


def test_unfollowing_removes_the_trail_from_the_list(client: FlaskClient, headers_for: Headers, trail_id: int) -> None:
    headers = headers_for("hiker", ANA)
    _put(client, headers, trail_id)
    assert len(get_followed_trails()) == 1
    client.delete(f"/api/trails/{trail_id}/follow", headers=headers)
    assert get_followed_trails() == []
