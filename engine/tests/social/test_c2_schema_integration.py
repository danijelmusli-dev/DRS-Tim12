"""The C2 tables on a real PostgreSQL: they can be created, and the constraints and cascades work.

Everything runs inside one transaction that is rolled back (PostgreSQL DDL is transactional), in its own schema, so
nothing is left behind. ``users`` belongs to C1 and is replaced by a minimal stand-in.
"""

from collections.abc import Iterator
from typing import Any

import pytest
from flask import Flask
from sqlalchemy import Column, Connection, Integer, MetaData, Table, func, insert, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import CreateSchema

import app.social.models
import app.trails.models  # noqa: F401  (importing registers the tables)
from app.extensions import db

pytestmark = pytest.mark.integration

SCHEMA = "c2_schema_test"
C2_TABLES = ("massifs", "tags", "trails", "trail_sections", "trail_tags", "ratings", "comments", "favorites")
TRAIL: dict[str, Any] = {
    "author_id": 1,
    "massif_id": 1,
    "name": "Midžor",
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
    "equipment": "Cipele",
}


def _schema_copy() -> MetaData:
    metadata = MetaData(naming_convention=db.metadata.naming_convention)
    Table("users", metadata, Column("id", Integer, primary_key=True))
    for name in C2_TABLES:
        db.metadata.tables[name].to_metadata(metadata)
    return metadata


@pytest.fixture
def schema(integration_app: Flask) -> Iterator[tuple[Connection, MetaData]]:
    with db.engine.connect() as connection:
        transaction = connection.begin()
        connection.execute(CreateSchema(SCHEMA))
        scoped = connection.execution_options(schema_translate_map={None: SCHEMA})
        metadata = _schema_copy()
        metadata.create_all(scoped, checkfirst=False)
        scoped.execute(insert(metadata.tables["users"]).values(id=1))
        scoped.execute(insert(metadata.tables["massifs"]).values(name="Stara planina"))
        try:
            yield scoped, metadata
        finally:
            transaction.rollback()


def _count(connection: Connection, table: Table) -> int:
    return connection.execute(select(func.count()).select_from(table)).scalar_one()


def test_deleting_a_trail_cascades(schema: tuple[Connection, MetaData]) -> None:
    connection, metadata = schema
    tables = metadata.tables
    connection.execute(insert(tables["trails"]).values(TRAIL))
    connection.execute(insert(tables["tags"]).values(code="marked"))
    connection.execute(insert(tables["trail_tags"]).values(trail_id=1, tag_id=1))
    connection.execute(insert(tables["trail_sections"]).values(trail_id=1, position=1, description="Uspon"))
    connection.execute(insert(tables["ratings"]).values(user_id=1, trail_id=1, value=5))
    connection.execute(insert(tables["comments"]).values(user_id=1, trail_id=1, title="A", text="B"))
    connection.execute(insert(tables["favorites"]).values(user_id=1, trail_id=1))

    connection.execute(tables["trails"].delete())

    for name in ("trail_tags", "trail_sections", "ratings", "comments", "favorites"):
        assert _count(connection, tables[name]) == 0, name
    assert _count(connection, tables["massifs"]) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"difficulty": "extreme"},
        {"trail_type": "other"},
        {"peak_lat": 91},
        {"length_km": 0},
        {"group_size": 0},
        {"massif_id": 999},
    ],
)
def test_invalid_trail_is_rejected(schema: tuple[Connection, MetaData], change: dict[str, Any]) -> None:
    connection, metadata = schema
    with pytest.raises(IntegrityError):
        connection.execute(insert(metadata.tables["trails"]).values(TRAIL | change))


def test_rating_is_unique_per_user_and_trail(schema: tuple[Connection, MetaData]) -> None:
    connection, metadata = schema
    connection.execute(insert(metadata.tables["trails"]).values(TRAIL))
    connection.execute(insert(metadata.tables["ratings"]).values(user_id=1, trail_id=1, value=4))
    with pytest.raises(IntegrityError):
        connection.execute(insert(metadata.tables["ratings"]).values(user_id=1, trail_id=1, value=5))


def test_massif_in_use_cannot_be_deleted(schema: tuple[Connection, MetaData]) -> None:
    connection, metadata = schema
    connection.execute(insert(metadata.tables["trails"]).values(TRAIL))
    with pytest.raises(IntegrityError):
        connection.execute(metadata.tables["massifs"].delete())


def test_section_positions_are_checked_at_the_end_of_the_transaction(schema: tuple[Connection, MetaData]) -> None:
    connection, metadata = schema
    sections = metadata.tables["trail_sections"]
    connection.execute(insert(metadata.tables["trails"]).values(TRAIL))
    connection.execute(insert(sections).values(trail_id=1, position=1, description="Stara"))
    connection.execute(insert(sections).values(trail_id=1, position=1, description="Nova"))
    connection.execute(sections.delete().where(sections.c.description == "Stara"))
    connection.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    with pytest.raises(IntegrityError):
        connection.execute(insert(sections).values(trail_id=1, position=1, description="Duplikat"))
