"""Fixtures for the trails tests: the users tables of C1 plus the C2 tables, with a massif list and the tags."""

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import Table

from app.extensions import db
from app.social import models as social_models  # noqa: F401  (registers the tables on the metadata)
from app.trails.models import Massif, Tag
from app.trails.types import TagCode
from app.users.models import User
from tests.auth.conftest import bearer, log_in, make_user  # noqa: F401
from tests.c1_fixtures import users_db  # noqa: F401

C2_TABLE_NAMES = ("massifs", "tags", "trails", "trail_sections", "trail_tags", "ratings", "comments", "favorites")
C2_TABLES: list[Table] = [db.metadata.tables[name] for name in C2_TABLE_NAMES]
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 16


@pytest.fixture
def trails_db(users_db: Flask) -> Iterator[Flask]:  # noqa: F811
    db.metadata.drop_all(db.engine, tables=C2_TABLES)
    db.metadata.create_all(db.engine, tables=C2_TABLES)
    db.session.add_all([Massif(name="Stara planina"), Massif(name="Kopaonik")])
    db.session.add_all([Tag(code=code) for code in TagCode])
    db.session.commit()
    yield users_db
    db.session.remove()
    db.metadata.drop_all(db.engine, tables=C2_TABLES)


@pytest.fixture
def trails_client(trails_db: Flask) -> FlaskClient:
    return trails_db.test_client()


@pytest.fixture
def headers_for(trails_client: FlaskClient, make_user: Callable[..., User]) -> Callable[..., dict[str, str]]:  # noqa: F811
    """Create a user with ``role`` and return the headers of a logged-in request."""

    def headers(role: str = "author", email: str = "author@example.com") -> dict[str, str]:
        make_user(email=email, role=role)
        return bearer(log_in(trails_client, email))

    return headers


@pytest.fixture
def trail_body(trails_db: Flask) -> dict[str, Any]:
    massif_id = db.session.scalar(db.select(Massif.id).where(Massif.name == "Stara planina"))
    return {
        "name": "Uspon na Midžor",
        "massif_id": massif_id,
        "trail_type": "summit",
        "length_km": 14.2,
        "ascent_m": 980,
        "peak_elevation_m": 2169,
        "peak_lat": 43.3953,
        "peak_lon": 22.6783,
        "season": "summer",
        "start_time_of_day": "early_morning",
        "duration_min": 360,
        "difficulty": "hard",
        "group_size": 4,
        "equipment": "Planinarske cipele\nVetrovka",
        "sections": [{"description": "Od doma do sedla."}, {"description": "Grebenom do vrha."}],
        "tags": ["water_source", "marked"],
    }
