"""Trail create, read, update and delete over the API (REQ-22 – REQ-25, REQ-69; T-1.5)."""

import io
from collections.abc import Callable
from typing import Any

import pytest
from flask.testing import FlaskClient
from sqlalchemy import event, func

from app.extensions import db
from app.social import services as social_services
from app.social.models import Comment, Favorite, Rating
from app.trails import services
from app.trails.models import Trail, TrailSection, trail_tags
from app.uploads.models import Image
from app.uploads.services import upload_image
from app.users.models import User
from tests.trails.conftest import JPEG, PNG
from tests.uploads.conftest import file_of

pytestmark = pytest.mark.integration

Headers = Callable[..., dict[str, str]]
OTHER = "other@example.com"


def _create(client: FlaskClient, headers: dict[str, str], body: dict[str, Any]) -> int:
    response = client.post("/api/trails", json=body, headers=headers)
    assert response.status_code == 201, response.get_json()
    trail_id: int = response.get_json()["data"]["id"]
    return trail_id


def _put_image(client: FlaskClient, headers: dict[str, str], trail_id: int, data: bytes = PNG) -> Any:
    return client.put(
        f"/api/trails/{trail_id}/image",
        data={"image": (io.BytesIO(data), "photo.png")},
        content_type="multipart/form-data",
        headers=headers,
    )


def _count(source: Any) -> int:
    return db.session.scalar(db.select(func.count()).select_from(source)) or 0


# ----- create -----


def test_an_author_publishes_a_trail_and_gets_the_full_object(
    trails_client: FlaskClient, headers_for: Headers, trail_body: dict[str, Any]
) -> None:
    headers = headers_for()
    response = trails_client.post("/api/trails", json=trail_body, headers=headers)
    assert response.status_code == 201
    trail = response.get_json()["data"]
    assert trail["name"] == "Uspon na Midžor"
    assert trail["massif"] == {"id": trail_body["massif_id"], "name": "Stara planina"}
    plain = (
        "trail_type", "length_km", "ascent_m", "peak_elevation_m", "peak_lat", "peak_lon",
        "season", "start_time_of_day", "duration_min", "difficulty", "group_size",
    )  # fmt: skip
    assert {name: trail[name] for name in plain} == {name: trail_body[name] for name in plain}
    assert trail["equipment"] == "Planinarske cipele\nVetrovka"
    assert trail["sections"] == [
        {"position": 1, "description": "Od doma do sedla."},
        {"position": 2, "description": "Grebenom do vrha."},
    ]
    assert trail["tags"] == ["marked", "water_source"]
    assert trail["author"]["first_name"] == "Marko"
    assert (trail["image_url"], trail["avg_rating"], trail["rating_count"], trail["favorites_count"]) == (
        None,
        None,
        0,
        0,
    )
    assert (trail["my_rating"], trail["is_favorite"]) == (None, False)
    assert trail["created_at"].endswith("Z")
    assert trails_client.get(f"/api/trails/{trail['id']}", headers=headers).get_json()["data"] == trail


@pytest.mark.parametrize("role", ["hiker", "admin"])
def test_only_an_author_may_publish(
    trails_client: FlaskClient, headers_for: Headers, trail_body: dict[str, Any], role: str
) -> None:
    response = trails_client.post("/api/trails", json=trail_body, headers=headers_for(role))
    assert response.status_code == 403
    assert _count(Trail) == 0


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/massifs"),
        ("get", "/api/trails/1"),
        ("post", "/api/trails"),
        ("put", "/api/trails/1"),
        ("delete", "/api/trails/1"),
        ("put", "/api/trails/1/image"),
        ("delete", "/api/trails/1/image"),
    ],
)
def test_every_endpoint_needs_a_login(trails_client: FlaskClient, method: str, path: str) -> None:
    assert getattr(trails_client, method)(path).status_code == 401


@pytest.mark.parametrize(
    ("field", "value", "error_field"),
    [
        ("peak_lat", 91, "peak_lat"),
        ("peak_lat", -90.5, "peak_lat"),
        ("peak_lon", 181, "peak_lon"),
        ("peak_lat", "43.4", "peak_lat"),
        ("peak_lon", True, "peak_lon"),
        ("peak_lat", None, "peak_lat"),
        ("name", "ab", "name"),
        ("name", "   a   ", "name"),
        ("name", "Midzor\nvrh", "name"),
        ("name", 12, "name"),
        ("massif_id", 999_999, "massif_id"),
        ("massif_id", 2**40, "massif_id"),
        ("massif_id", "1", "massif_id"),
        ("length_km", 0, "length_km"),
        ("length_km", 1000.01, "length_km"),
        ("length_km", 1.234, "length_km"),
        ("ascent_m", -1, "ascent_m"),
        ("ascent_m", 10.5, "ascent_m"),
        ("peak_elevation_m", 9001, "peak_elevation_m"),
        ("duration_min", 0, "duration_min"),
        ("group_size", True, "group_size"),
        ("group_size", 101, "group_size"),
        ("difficulty", "extreme", "difficulty"),
        ("trail_type", "circle", "trail_type"),
        ("season", "monsoon", "season"),
        ("start_time_of_day", "night", "start_time_of_day"),
        ("equipment", "   ", "equipment"),
        ("equipment", "a\x00b", "equipment"),
        ("equipment", "x" * 2001, "equipment"),
        ("sections", [], "sections"),
        ("sections", [{"description": "a"}] * 51, "sections"),
        ("sections", [{"description": ""}], "sections.0.description"),
        ("sections", [{"description": "a", "position": 3}], "sections.0.position"),
        ("tags", ["marked", "marked"], "tags"),
        ("tags", ["free_wifi"], "tags.0"),
        ("author_id", 1, "author_id"),
        ("peak_lat", 10**400, "peak_lat"),
        ("name", "Vrh \ud800", "name"),
        ("sections", "text", "sections"),
        ("tags", "marked", "tags"),
    ],
)
def test_invalid_fields_are_422_and_nothing_is_stored(
    trails_client: FlaskClient,
    headers_for: Headers,
    trail_body: dict[str, Any],
    field: str,
    value: Any,
    error_field: str,
) -> None:
    response = trails_client.post("/api/trails", json={**trail_body, field: value}, headers=headers_for())
    assert response.status_code == 422, response.get_json()
    assert error_field in response.get_json()["error"]["details"]
    assert _count(Trail) == 0


@pytest.mark.parametrize("field", ["peak_lat", "peak_lon", "name", "sections", "equipment"])
def test_required_fields(
    trails_client: FlaskClient, headers_for: Headers, trail_body: dict[str, Any], field: str
) -> None:
    del trail_body[field]
    response = trails_client.post("/api/trails", json=trail_body, headers=headers_for())
    assert response.status_code == 422
    assert field in response.get_json()["error"]["details"]


def test_the_limits_themselves_and_missing_tags_are_accepted(
    trails_client: FlaskClient, headers_for: Headers, trail_body: dict[str, Any]
) -> None:
    del trail_body["tags"]
    edge = {"peak_lat": -90, "peak_lon": 180, "length_km": 1000, "ascent_m": 0, "name": "abc"}
    response = trails_client.post("/api/trails", json={**trail_body, **edge}, headers=headers_for())
    assert response.status_code == 201, response.get_json()
    assert response.get_json()["data"]["tags"] == []


@pytest.mark.parametrize("body", [b"", b"[1]", b"{not json", b'{"peak_lat": NaN}'])
def test_a_body_that_is_not_a_usable_json_object_is_refused(
    trails_client: FlaskClient, headers_for: Headers, body: bytes
) -> None:
    response = trails_client.post("/api/trails", data=body, headers=headers_for())
    assert response.status_code in (400, 422)


# ----- read -----


@pytest.mark.parametrize("trail_id", ["999999", "99999999999", "abc"])
def test_an_unknown_trail_is_404(trails_client: FlaskClient, headers_for: Headers, trail_id: str) -> None:
    assert trails_client.get(f"/api/trails/{trail_id}", headers=headers_for("hiker")).status_code == 404


def test_details_show_ratings_and_favorites_for_the_viewer(
    trails_client: FlaskClient, headers_for: Headers, trail_body: dict[str, Any], make_user: Callable[..., User]
) -> None:
    trail_id = _create(trails_client, headers_for(), trail_body)
    viewer_headers = headers_for("hiker", "hiker@example.com")
    viewer = db.session.scalar(db.select(User).where(User.email == "hiker@example.com"))
    assert viewer is not None
    others = [make_user(email=f"r{number}@example.com") for number in range(2)]
    db.session.add_all(
        [
            Rating(user_id=viewer.id, trail_id=trail_id, value=5),
            Rating(user_id=others[0].id, trail_id=trail_id, value=4),
            Rating(user_id=others[1].id, trail_id=trail_id, value=4),
            Favorite(user_id=viewer.id, trail_id=trail_id),
        ]
    )
    db.session.commit()
    trail = trails_client.get(f"/api/trails/{trail_id}", headers=viewer_headers).get_json()["data"]
    assert (trail["avg_rating"], trail["rating_count"], trail["favorites_count"]) == (4.33, 3, 1)
    assert (trail["my_rating"], trail["is_favorite"]) == (5, True)


def test_massifs_are_listed_by_name(trails_client: FlaskClient, headers_for: Headers) -> None:
    response = trails_client.get("/api/massifs", headers=headers_for("hiker"))
    assert [massif["name"] for massif in response.get_json()["data"]] == ["Kopaonik", "Stara planina"]


# ----- update -----


def test_the_author_replaces_the_trail_with_its_sections_and_tags(
    trails_client: FlaskClient, headers_for: Headers, trail_body: dict[str, Any]
) -> None:
    headers = headers_for()
    trail_id = _create(trails_client, headers, trail_body)
    scalars = {
        "trail_type": "ridge",
        "length_km": 3.5,
        "ascent_m": 120,
        "peak_elevation_m": 800,
        "peak_lat": 44.1,
        "peak_lon": 19.4,
        "season": "winter",
        "start_time_of_day": "midday",
        "duration_min": 90,
        "difficulty": "easy",
        "group_size": 2,
        "equipment": "Štapovi",
    }
    changed = {
        **trail_body,
        **scalars,
        "name": "Novi naziv",
        "sections": [{"description": "Jedina deonica."}],
        "tags": [],
    }
    response = trails_client.put(f"/api/trails/{trail_id}", json=changed, headers=headers)
    assert response.status_code == 200, response.get_json()
    trail = response.get_json()["data"]
    assert (trail["name"], trail["tags"]) == ("Novi naziv", [])
    assert {name: trail[name] for name in scalars} == scalars
    assert trail["sections"] == [{"position": 1, "description": "Jedina deonica."}]
    assert _count(TrailSection) == 1
    assert _count(trail_tags) == 0


def test_changing_only_the_sections_moves_updated_at(
    trails_client: FlaskClient, headers_for: Headers, trail_body: dict[str, Any]
) -> None:
    headers = headers_for()
    trail_id = _create(trails_client, headers, trail_body)
    before = db.session.get_one(Trail, trail_id).updated_at
    db.session.rollback()
    changed = {**trail_body, "sections": [{"description": "Druga."}]}
    assert trails_client.put(f"/api/trails/{trail_id}", json=changed, headers=headers).status_code == 200
    db.session.expire_all()
    assert db.session.get_one(Trail, trail_id).updated_at > before


@pytest.mark.parametrize("role", ["author", "hiker", "admin"])
def test_nobody_else_may_change_or_delete_a_trail(
    trails_client: FlaskClient, headers_for: Headers, trail_body: dict[str, Any], role: str
) -> None:
    trail_id = _create(trails_client, headers_for(), trail_body)
    other = headers_for(role, OTHER)
    url = f"/api/trails/{trail_id}"
    # 403 also when the body is invalid: access is checked first.
    assert trails_client.put(url, json={}, headers=other).status_code == 403
    assert trails_client.put(url, json={**trail_body, "name": "Ukradeno"}, headers=other).status_code == 403
    assert trails_client.delete(url, headers=other).status_code == 403
    assert _put_image(trails_client, other, trail_id).status_code == 403
    assert trails_client.delete(f"{url}/image", headers=other).status_code == 403
    assert db.session.get_one(Trail, trail_id).name == "Uspon na Midžor"
    assert _count(Image) == 0


def test_changing_a_missing_trail_is_404(trails_client: FlaskClient, headers_for: Headers) -> None:
    headers = headers_for()
    assert trails_client.put("/api/trails/999999", json={}, headers=headers).status_code == 404
    assert trails_client.delete("/api/trails/999999", headers=headers).status_code == 404
    assert _put_image(trails_client, headers, 999_999).status_code == 404
    assert _count(Image) == 0


# ----- delete -----


def test_deleting_removes_everything_that_belongs_to_the_trail(
    trails_client: FlaskClient, headers_for: Headers, trail_body: dict[str, Any]
) -> None:
    headers = headers_for()
    trail_id = _create(trails_client, headers, trail_body)
    assert _put_image(trails_client, headers, trail_id).status_code == 200
    author_id = db.session.get_one(Trail, trail_id).author_id
    comment_image = upload_image(file_of(JPEG), owner_id=author_id)
    db.session.add_all(
        [
            Comment(user_id=author_id, trail_id=trail_id, title="t", text="x", image_url=comment_image),
            Comment(user_id=author_id, trail_id=trail_id, title="t", text="x"),
            Rating(user_id=author_id, trail_id=trail_id, value=3),
            Favorite(user_id=author_id, trail_id=trail_id),
        ]
    )
    db.session.commit()

    response = trails_client.delete(f"/api/trails/{trail_id}", headers=headers)

    assert response.status_code == 204
    for source in (Trail, TrailSection, trail_tags, Comment, Rating, Favorite, Image):
        assert _count(source) == 0, source
    assert trails_client.get(f"/api/trails/{trail_id}", headers=headers).status_code == 404


def test_a_failing_image_cleanup_does_not_fail_the_delete(
    trails_client: FlaskClient, headers_for: Headers, trail_body: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = headers_for()
    trail_id = _create(trails_client, headers, trail_body)
    _put_image(trails_client, headers, trail_id)

    def broken(url: str) -> None:
        raise RuntimeError("storage down")

    monkeypatch.setattr(services, "delete_image", broken)
    assert trails_client.delete(f"/api/trails/{trail_id}", headers=headers).status_code == 204
    assert _count(Trail) == 0


# ----- image -----


def test_the_image_is_stored_served_replaced_and_removed(
    trails_client: FlaskClient, headers_for: Headers, trail_body: dict[str, Any]
) -> None:
    headers = headers_for()
    trail_id = _create(trails_client, headers, trail_body)
    first = _put_image(trails_client, headers, trail_id).get_json()["data"]["image_url"]
    assert trails_client.get(first).data == PNG
    second = _put_image(trails_client, headers, trail_id, JPEG).get_json()["data"]["image_url"]
    assert second != first
    assert trails_client.get(first).status_code == 404
    assert trails_client.get(f"/api/trails/{trail_id}", headers=headers).get_json()["data"]["image_url"] == second

    assert trails_client.delete(f"/api/trails/{trail_id}/image", headers=headers).status_code == 204
    assert trails_client.delete(f"/api/trails/{trail_id}/image", headers=headers).status_code == 204
    assert trails_client.get(second).status_code == 404
    assert db.session.get_one(Trail, trail_id).image_url is None


def test_image_errors_leave_the_trail_as_it_was(
    trails_client: FlaskClient, headers_for: Headers, trail_body: dict[str, Any]
) -> None:
    headers = headers_for()
    trail_id = _create(trails_client, headers, trail_body)
    url = _put_image(trails_client, headers, trail_id).get_json()["data"]["image_url"]
    assert _put_image(trails_client, headers, trail_id, b"just text").status_code == 415
    assert trails_client.put(f"/api/trails/{trail_id}/image", headers=headers).status_code == 422
    assert db.session.get_one(Trail, trail_id).image_url == url
    assert _count(Image) == 1


def test_a_new_image_is_discarded_when_the_trail_cannot_be_updated(
    trails_client: FlaskClient, headers_for: Headers, trail_body: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = headers_for()
    trail_id = _create(trails_client, headers, trail_body)
    original = upload_image

    def upload_then_delete_trail(*args: Any, **kwargs: Any) -> str:
        url = original(*args, **kwargs)
        db.session.execute(db.delete(Trail).where(Trail.id == trail_id))  # another request was faster
        db.session.commit()
        return url

    monkeypatch.setattr(services, "upload_image", upload_then_delete_trail)
    assert _put_image(trails_client, headers, trail_id).status_code == 404
    assert _count(Image) == 0


@pytest.mark.parametrize(
    ("field", "items"),
    [("sections", [{"description": ""}] * 51), ("tags", ["free_wifi"] * 6)],
)
def test_a_too_long_list_is_refused_without_validating_its_items(
    trails_client: FlaskClient,
    headers_for: Headers,
    trail_body: dict[str, Any],
    field: str,
    items: list[Any],
) -> None:
    response = trails_client.post("/api/trails", json={**trail_body, field: items}, headers=headers_for())
    assert response.status_code == 422
    details = response.get_json()["error"]["details"]
    assert [key for key in details if key.startswith(field)] == [field]


# ----- row lock -----


@pytest.mark.parametrize("change", ["update", "delete", "set image", "remove image"])
def test_every_change_locks_the_trail_row(
    trails_client: FlaskClient, headers_for: Headers, trail_body: dict[str, Any], change: str
) -> None:
    headers = headers_for()
    trail_id = _create(trails_client, headers, trail_body)
    url = f"/api/trails/{trail_id}"
    assert _put_image(trails_client, headers, trail_id).status_code == 200
    statements: list[str] = []

    def record(conn: Any, cursor: Any, statement: str, *args: Any) -> None:
        statements.append(statement)

    event.listen(db.engine, "before_cursor_execute", record)
    try:
        if change == "update":
            response = trails_client.put(url, json=trail_body, headers=headers)
        elif change == "delete":
            response = trails_client.delete(url, headers=headers)
        elif change == "set image":
            response = _put_image(trails_client, headers, trail_id, JPEG)
        else:
            response = trails_client.delete(f"{url}/image", headers=headers)
    finally:
        event.remove(db.engine, "before_cursor_execute", record)

    assert response.status_code in (200, 204)
    assert any("FROM trails" in sql and "FOR UPDATE" in sql for sql in statements)


# ----- caches -----


def test_every_change_invalidates_the_trail_caches(
    trails_client: FlaskClient, headers_for: Headers, trail_body: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(social_services, "invalidate_trail_caches", lambda: calls.append("x"))
    headers = headers_for()
    trail_id = _create(trails_client, headers, trail_body)
    trails_client.put(f"/api/trails/{trail_id}", json=trail_body, headers=headers)
    _put_image(trails_client, headers, trail_id)
    trails_client.delete(f"/api/trails/{trail_id}/image", headers=headers)
    trails_client.delete(f"/api/trails/{trail_id}", headers=headers)
    assert len(calls) == 5

    calls.clear()
    trails_client.post("/api/trails", json={}, headers=headers)
    assert calls == []
