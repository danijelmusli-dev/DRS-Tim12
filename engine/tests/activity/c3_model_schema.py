"""Test helpers for the C3 models (used by the activity, notifications and reports model tests).

``users`` (C1) and ``trails`` (C2) have no models yet, so the C3 tables are copied into a separate ``MetaData`` next to
minimal parent tables. ``db.metadata`` is never changed. On PostgreSQL everything lives in a throwaway schema, so a
test can never drop a real table of the test database.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Final

import pytest
from sqlalchemy import Column, Engine, Integer, MetaData, Table, delete, insert, select, text, update
from sqlalchemy.engine import RowMapping
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import CreateSchema, DropSchema

from app.activity.models import Follow, TrailLog
from app.extensions import NAMING_CONVENTION
from app.notifications.models import Notification
from app.reports.models import Report

C3_TABLES: Final = ("trail_logs", "follows", "notifications", "reports")


def build_test_metadata() -> MetaData:
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    for parent in ("users", "trails"):
        Table(parent, metadata, Column("id", Integer, primary_key=True))
    for model in (TrailLog, Follow, Notification, Report):
        model.metadata.tables[model.__tablename__].to_metadata(metadata)
    return metadata


class C3Database:
    """Core access to the copied tables; every call runs in its own transaction."""

    def __init__(self, engine: Engine, schema: str) -> None:
        self.schema = schema
        self.metadata = build_test_metadata()
        self._engine = engine.execution_options(schema_translate_map={None: schema})

    def create(self) -> None:
        with self._engine.begin() as connection:
            connection.execute(CreateSchema(self.schema))
            self.metadata.create_all(connection)

    def drop(self) -> None:
        with self._engine.begin() as connection:
            connection.execute(DropSchema(self.schema, cascade=True, if_exists=True))

    def insert(self, table_name: str, **values: Any) -> RowMapping:
        table = self.metadata.tables[table_name]
        with self._engine.begin() as connection:
            return connection.execute(insert(table).values(**values).returning(*table.c)).mappings().one()

    def update(self, table_name: str, row_id: int, **values: Any) -> RowMapping:
        table = self.metadata.tables[table_name]
        statement = update(table).where(table.c.id == row_id).values(**values).returning(*table.c)
        with self._engine.begin() as connection:
            return connection.execute(statement).mappings().one()

    def delete(self, table_name: str, row_id: int) -> None:
        table = self.metadata.tables[table_name]
        with self._engine.begin() as connection:
            connection.execute(delete(table).where(table.c.id == row_id))

    def rows(self, table_name: str) -> list[RowMapping]:
        table = self.metadata.tables[table_name]
        with self._engine.connect() as connection:
            return list(connection.execute(select(table).order_by(*table.primary_key.columns)).mappings())

    def catalog(self, query: str) -> list[str]:
        """First column of a catalog query that filters on the ``:schema`` parameter."""
        with self._engine.connect() as connection:
            return [str(value) for value in connection.execute(text(query), {"schema": self.schema}).scalars()]


@contextmanager
def c3_database(engine: Engine) -> Iterator[C3Database]:
    database = C3Database(engine, f"c3_models_test_{uuid.uuid4().hex}")
    try:
        database.create()
        yield database
    finally:
        database.drop()


@contextmanager
def violates(constraint_name: str) -> Iterator[None]:
    """The block must fail on exactly this constraint."""
    with pytest.raises(IntegrityError) as caught:
        yield
    diagnostics = getattr(caught.value.orig, "diag", None)
    assert diagnostics is not None
    assert diagnostics.constraint_name == constraint_name
