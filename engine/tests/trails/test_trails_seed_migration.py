"""The data migration of T-1.5 inserts the massifs and the tags, and its downgrade keeps what trails use."""

from collections.abc import Iterator

import pytest
from flask import Flask
from flask_migrate import downgrade, upgrade
from sqlalchemy import text

from app.extensions import db
from app.factory import MIGRATIONS_DIR
from app.models import register_models
from app.trails.types import TagCode

pytestmark = pytest.mark.integration

SCHEMA_REVISION = "4cbec8b7d9b2"
SEED_REVISION = "b7e2c4a91f3d"


def _empty_schema() -> None:
    register_models()
    db.metadata.drop_all(db.engine)
    with db.engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS alembic_version"))


@pytest.fixture
def seeded(integration_app: Flask) -> Iterator[None]:
    _empty_schema()
    upgrade(directory=str(MIGRATIONS_DIR), revision=SEED_REVISION)
    yield
    db.session.remove()
    _empty_schema()


def _values(query: str) -> set[str]:
    with db.engine.connect() as connection:
        return set(connection.execute(text(query)).scalars())


@pytest.mark.usefixtures("seeded")
def test_upgrade_inserts_the_massifs_and_every_tag() -> None:
    assert _values("SELECT name FROM massifs") == {"Stara planina", "Kopaonik", "Tara", "Zlatibor"}
    assert _values("SELECT code FROM tags") == {tag.value for tag in TagCode}


@pytest.mark.usefixtures("seeded")
def test_downgrade_removes_unused_rows_and_keeps_used_ones() -> None:
    with db.engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (first_name, last_name, email, password_hash, birth_date, gender, country, street,"
                " street_number, role) VALUES ('A', 'B', 'a@example.com', 'x', '1990-01-01', 'other', 'c', 's', '1',"
                " 'author')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO trails (author_id, massif_id, name, trail_type, length_km, ascent_m, peak_elevation_m,"
                " peak_lat, peak_lon, season, start_time_of_day, duration_min, difficulty, group_size, equipment)"
                " SELECT u.id, m.id, 'Staza', 'loop', 1, 1, 1, 0, 0, 'summer', 'morning', 1, 'easy', 1, 'x'"
                " FROM users u, massifs m WHERE m.name = 'Tara'"
            )
        )
    downgrade(directory=str(MIGRATIONS_DIR), revision=SCHEMA_REVISION)
    assert _values("SELECT name FROM massifs") == {"Tara"}
    assert _values("SELECT code FROM tags") == set()
