"""Fixtures for the traversal log tests: the C1 and C2 tables of ``trails_db`` plus the C3 tables."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date, timedelta
from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import Table, event

from app.activity import models as activity_models  # noqa: F401  (registers the tables on the metadata)
from app.extensions import db
from app.notifications import models as notification_models  # noqa: F401
from app.users.models import User
from tests.auth.conftest import make_user  # noqa: F401
from tests.c1_fixtures import users_db  # noqa: F401
from tests.trails.conftest import headers_for, trail_body, trails_client, trails_db  # noqa: F401

C3_TABLES: list[Table] = [db.metadata.tables[name] for name in ("trail_logs", "follows", "notifications")]

Headers = Callable[..., dict[str, str]]


@pytest.fixture
def logs_db(trails_db: Flask) -> Iterator[Flask]:  # noqa: F811
    db.metadata.drop_all(db.engine, tables=C3_TABLES)
    db.metadata.create_all(db.engine, tables=C3_TABLES)
    yield trails_db
    db.session.remove()
    db.metadata.drop_all(db.engine, tables=C3_TABLES)


@pytest.fixture
def client(logs_db: Flask) -> FlaskClient:
    return logs_db.test_client()


@pytest.fixture
def trail_id(client: FlaskClient, headers_for: Headers, trail_body: dict[str, Any]) -> int:  # noqa: F811
    """A published trail (its author is ``author@example.com``)."""
    response = client.post("/api/trails", json=trail_body, headers=headers_for("author", "author@example.com"))
    assert response.status_code == 201, response.get_json()
    published: int = response.get_json()["data"]["id"]
    return published


def user_id_of(email: str) -> int:
    return db.session.scalar(db.select(User.id).where(User.email == email)) or 0


def log_body(**overrides: Any) -> dict[str, Any]:
    """A valid log input as JSON (4 h 5 min, 14.2 km, snow)."""
    body: dict[str, Any] = {
        "traversed_on": (date.today() - timedelta(days=3)).isoformat(),  # noqa: DTZ011
        "duration_hours": 4,
        "duration_minutes": 5,
        "distance_km": 14.2,
        "weather_condition": "snow",
    }
    body.update(overrides)
    return body


def post_log(client: FlaskClient, headers: dict[str, str], trail_id: int, **overrides: Any) -> dict[str, Any]:
    """Log a traversal through the API and return the response body."""
    response = client.post(f"/api/trails/{trail_id}/logs", json=log_body(**overrides), headers=headers)
    assert response.status_code == 201, response.get_json()
    body: dict[str, Any] = response.get_json()
    return body


@contextmanager
def recorded_statements() -> Iterator[list[str]]:
    """The SQL statements sent while the block runs."""
    seen: list[str] = []

    def record(_conn: Any, _cursor: Any, statement: str, *_rest: Any) -> None:
        seen.append(statement)

    event.listen(db.engine, "before_cursor_execute", record)
    try:
        yield seen
    finally:
        event.remove(db.engine, "before_cursor_execute", record)
