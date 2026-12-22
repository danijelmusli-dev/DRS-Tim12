"""Trail list, search, filters, sorting and pagination over the API (REQ-23; T-1.6)."""

from collections.abc import Callable
from typing import Any

import pytest
from flask.testing import FlaskClient
from sqlalchemy import event

from app.extensions import db
from app.social.models import Favorite, Rating
from app.trails.models import Massif, Trail
from app.users.models import User

pytestmark = pytest.mark.integration

Headers = Callable[..., dict[str, str]]


def _massif_id(name: str) -> int:
    massif_id: int | None = db.session.scalar(db.select(Massif.id).where(Massif.name == name))
    assert massif_id is not None
    return massif_id


def _publish(client: FlaskClient, headers: dict[str, str], body: dict[str, Any], **changes: Any) -> int:
    response = client.post("/api/trails", json={**body, **changes}, headers=headers)
    assert response.status_code == 201, response.get_json()
    trail_id: int = response.get_json()["data"]["id"]
    return trail_id


def _list(client: FlaskClient, headers: dict[str, str], query: str = "") -> Any:
    return client.get(f"/api/trails?{query}", headers=headers)


def _names(response: Any) -> list[str]:
    assert response.status_code == 200, response.get_json()
    return [trail["name"] for trail in response.get_json()["data"]]


@pytest.fixture
def hiker(headers_for: Headers) -> dict[str, str]:
    return headers_for("hiker", "hiker@example.com")


@pytest.fixture
def catalog(
    trails_client: FlaskClient, headers_for: Headers, trail_body: dict[str, Any], hiker: dict[str, str]
) -> dict[str, int]:
    """Four trails of two massifs, created one after the other (so ``created_at`` grows with the ids)."""
    author = headers_for()
    kopaonik = _massif_id("Kopaonik")
    rows: dict[str, dict[str, Any]] = {
        "Midžor": {"difficulty": "hard", "trail_type": "summit"},
        "Jelak": {"difficulty": "easy", "trail_type": "loop", "massif_id": kopaonik},
        "Pančićev vrh": {"difficulty": "medium", "trail_type": "ridge", "massif_id": kopaonik},
        "Uz reku": {"difficulty": "easy", "trail_type": "riverside"},
    }
    return {name: _publish(trails_client, author, trail_body, name=name, **changes) for name, changes in rows.items()}


def test_every_trail_is_listed_newest_first_with_the_summary_fields(
    trails_client: FlaskClient, catalog: dict[str, int], hiker: dict[str, str]
) -> None:
    response = _list(trails_client, hiker)
    assert response.status_code == 200
    body = response.get_json()
    assert [trail["name"] for trail in body["data"]] == ["Uz reku", "Pančićev vrh", "Jelak", "Midžor"]
    assert body["meta"] == {"page": 1, "per_page": 20, "total": 4, "pages": 1}
    assert body["data"][-1] == {
        "id": catalog["Midžor"],
        "name": "Midžor",
        "massif": {"id": _massif_id("Stara planina"), "name": "Stara planina"},
        "trail_type": "summit",
        "length_km": 14.2,
        "ascent_m": 980,
        "peak_elevation_m": 2169,
        "difficulty": "hard",
        "duration_min": 360,
        "image_url": None,
        "author": {"id": body["data"][-1]["author"]["id"], "first_name": "Marko", "last_name": "Marković"},
        "avg_rating": None,
        "rating_count": 0,
        "favorites_count": 0,
    }


def test_the_list_needs_a_login(trails_client: FlaskClient) -> None:
    assert trails_client.get("/api/trails").status_code == 401


def test_an_empty_list_is_a_valid_page(trails_client: FlaskClient, hiker: dict[str, str]) -> None:
    body = _list(trails_client, hiker).get_json()
    assert body == {"data": [], "meta": {"page": 1, "per_page": 20, "total": 0, "pages": 0}}


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("difficulty=hard", ["Midžor"]),
        ("difficulty=easy", ["Uz reku", "Jelak"]),
        ("trail_type=ridge", ["Pančićev vrh"]),
        ("trail_type=loop&difficulty=easy", ["Jelak"]),
        ("trail_type=loop&difficulty=hard", []),
        ("q=jelak", ["Jelak"]),
        ("q=%20RE%20", ["Uz reku"]),
        ("q=vrh&difficulty=medium", ["Pančićev vrh"]),
        ("q=", ["Uz reku", "Pančićev vrh", "Jelak", "Midžor"]),
        ("q=%20%20", ["Uz reku", "Pančićev vrh", "Jelak", "Midžor"]),
        ("unknown=1&trail_type=summit", ["Midžor"]),
    ],
)
def test_filters_are_combined_with_and(
    trails_client: FlaskClient, catalog: dict[str, int], hiker: dict[str, str], query: str, expected: list[str]
) -> None:
    response = _list(trails_client, hiker, query)
    assert _names(response) == expected
    assert response.get_json()["meta"]["total"] == len(expected)


def test_the_massif_filter(trails_client: FlaskClient, catalog: dict[str, int], hiker: dict[str, str]) -> None:
    assert _names(_list(trails_client, hiker, f"massif_id={_massif_id('Kopaonik')}")) == ["Pančićev vrh", "Jelak"]
    assert _names(_list(trails_client, hiker, "massif_id=2147483647")) == []


@pytest.mark.parametrize(
    "query",
    [
        "difficulty=",
        "difficulty=extreme",
        "difficulty=HARD",
        "trail_type=cliff",
        "massif_id=abc",
        "massif_id=0",
        "massif_id=-1",
        "massif_id=2147483648",
        "massif_id=1.5",
        "massif_id=",
        f"q={'a' * 151}",
        "q=%00",
        "q=a%0Ab",
        "sort=id",
        "sort=-length_km",
        "sort=--name",
        "page=0",
        "page=x",
        "page=100001",
        "per_page=0",
        "per_page=101",
        "per_page=500",
    ],
)
def test_invalid_query_values_are_422(
    trails_client: FlaskClient, catalog: dict[str, int], hiker: dict[str, str], query: str
) -> None:
    response = _list(trails_client, hiker, query)
    assert response.status_code == 422, response.get_json()
    assert response.get_json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("q=" + "a" * 150, []),
        ("per_page=100", ["Uz reku", "Pančićev vrh", "Jelak", "Midžor"]),
    ],
)
def test_the_limits_themselves_are_accepted(
    trails_client: FlaskClient, catalog: dict[str, int], hiker: dict[str, str], query: str, expected: list[str]
) -> None:
    assert _names(_list(trails_client, hiker, query)) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("100%25", ["100% staza"]),
        ("%25", ["100% staza"]),
        ("_", ["a_b staza"]),
        ("a_b", ["a_b staza"]),
        ("%25%25", []),
        ("%5C", ["c\\d staza"]),
        ("c%5Cd", ["c\\d staza"]),
        ("%5C%25", []),
        ("staza", ["c\\d staza", "a_b staza", "100% staza", "Plain staza"]),
    ],
)
def test_percent_underscore_and_backslash_in_q_match_themselves(
    trails_client: FlaskClient,
    headers_for: Headers,
    trail_body: dict[str, Any],
    hiker: dict[str, str],
    name: str,
    expected: list[str],
) -> None:
    author = headers_for()
    for title in ("Plain staza", "100% staza", "a_b staza", "c\\d staza"):
        _publish(trails_client, author, trail_body, name=title)
    assert _names(_list(trails_client, hiker, f"q={name}")) == expected


@pytest.mark.parametrize(
    ("sort", "expected"),
    [
        ("name", ["Jelak", "Midžor", "Pančićev vrh", "Uz reku"]),
        ("-name", ["Uz reku", "Pančićev vrh", "Midžor", "Jelak"]),
        ("created_at", ["Midžor", "Jelak", "Pančićev vrh", "Uz reku"]),
        ("-created_at", ["Uz reku", "Pančićev vrh", "Jelak", "Midžor"]),
    ],
)
def test_sorting(
    trails_client: FlaskClient, catalog: dict[str, int], hiker: dict[str, str], sort: str, expected: list[str]
) -> None:
    assert _names(_list(trails_client, hiker, f"sort={sort}")) == expected


@pytest.mark.parametrize("sort", ["name", "-name", "created_at", "-created_at"])
def test_equal_sort_values_are_ordered_by_id_so_pages_do_not_repeat_or_skip(
    trails_client: FlaskClient, headers_for: Headers, trail_body: dict[str, Any], hiker: dict[str, str], sort: str
) -> None:
    author = headers_for()
    ids = [_publish(trails_client, author, trail_body, name="Ista staza") for _ in range(5)]
    # One transaction timestamp for all of them, as a bulk import would give.
    db.session.execute(db.update(Trail).values(created_at=db.select(db.func.min(Trail.created_at)).scalar_subquery()))
    db.session.commit()
    seen: list[int] = []
    for page in range(1, 4):
        response = _list(trails_client, hiker, f"sort={sort}&per_page=2&page={page}")
        seen += [trail["id"] for trail in response.get_json()["data"]]
    assert seen == (ids[::-1] if sort.startswith("-") else ids)


def test_pagination_meta_and_pages(trails_client: FlaskClient, catalog: dict[str, int], hiker: dict[str, str]) -> None:
    first = _list(trails_client, hiker, "sort=name&per_page=3").get_json()
    second = _list(trails_client, hiker, "sort=name&per_page=3&page=2").get_json()
    beyond = _list(trails_client, hiker, "sort=name&per_page=3&page=3").get_json()
    assert [trail["name"] for trail in first["data"]] == ["Jelak", "Midžor", "Pančićev vrh"]
    assert first["meta"] == {"page": 1, "per_page": 3, "total": 4, "pages": 2}
    assert [trail["name"] for trail in second["data"]] == ["Uz reku"]
    assert second["meta"] == {"page": 2, "per_page": 3, "total": 4, "pages": 2}
    assert beyond == {"data": [], "meta": {"page": 3, "per_page": 3, "total": 4, "pages": 2}}


def test_total_counts_only_the_filtered_trails(
    trails_client: FlaskClient, catalog: dict[str, int], hiker: dict[str, str]
) -> None:
    meta = _list(trails_client, hiker, "difficulty=easy&per_page=1").get_json()["meta"]
    assert meta == {"page": 1, "per_page": 1, "total": 2, "pages": 2}


def test_ratings_and_favorites_are_counted_per_trail(
    trails_client: FlaskClient,
    catalog: dict[str, int],
    hiker: dict[str, str],
    make_user: Callable[..., User],
) -> None:
    voters = [make_user(email=f"voter{number}@example.com") for number in range(3)]
    midzor, jelak = catalog["Midžor"], catalog["Jelak"]
    db.session.add_all(
        [
            Rating(user_id=voters[0].id, trail_id=midzor, value=5),
            Rating(user_id=voters[1].id, trail_id=midzor, value=4),
            Rating(user_id=voters[2].id, trail_id=midzor, value=4),
            Rating(user_id=voters[0].id, trail_id=jelak, value=2),
            Favorite(user_id=voters[0].id, trail_id=midzor),
            Favorite(user_id=voters[1].id, trail_id=midzor),
            Favorite(user_id=voters[1].id, trail_id=jelak),
        ]
    )
    db.session.commit()
    trails = {trail["name"]: trail for trail in _list(trails_client, hiker).get_json()["data"]}
    assert [trails["Midžor"][key] for key in ("avg_rating", "rating_count", "favorites_count")] == [4.33, 3, 2]
    assert [trails["Jelak"][key] for key in ("avg_rating", "rating_count", "favorites_count")] == [2.0, 1, 1]
    assert [trails["Uz reku"][key] for key in ("avg_rating", "rating_count", "favorites_count")] == [None, 0, 0]


def test_a_page_costs_a_fixed_number_of_queries(
    trails_client: FlaskClient, catalog: dict[str, int], hiker: dict[str, str]
) -> None:
    statements: list[str] = []

    def record(_conn: Any, _cursor: Any, statement: str, *_args: Any) -> None:
        statements.append(statement)

    event.listen(db.engine, "before_cursor_execute", record)
    try:
        assert len(_names(_list(trails_client, hiker, "per_page=4"))) == 4
        small = len(statements)
        statements.clear()
        assert len(_names(_list(trails_client, hiker, "per_page=2"))) == 2
    finally:
        event.remove(db.engine, "before_cursor_execute", record)
    assert small == len(statements)
