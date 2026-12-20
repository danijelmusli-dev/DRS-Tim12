"""TrailLog and Follow models against docs/contracts/db-schema.md (C3)."""

import subprocess
import sys
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from flask import Flask

from app.activity.types import WeatherCondition
from app.extensions import db
from tests.activity import c3_model_contract as contract
from tests.activity.c3_model_schema import C3_TABLES, C3Database, c3_database, violates

IDENTITY = "INTEGER GENERATED ALWAYS AS IDENTITY"
TIMESTAMP_NOW = "TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL"
ENGINE_DIR = Path(__file__).resolve().parents[2]

# A fresh interpreter: inside pytest the models are already imported, which would hide a missing import in routes.py.
REGISTRATION_SCRIPT = """
from app.extensions import db
from app.factory import create_app

create_app(env={env!r})
print(",".join(sorted(db.metadata.tables)))
"""


def test_create_app_registers_the_c3_tables(unit_env: dict[str, str]) -> None:
    result = subprocess.run(  # noqa: S603 (own interpreter, constant script)
        [sys.executable, "-c", REGISTRATION_SCRIPT.format(env=unit_env)],
        cwd=ENGINE_DIR,  # `app` is importable from here, wherever pytest was started
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert set(result.stdout.strip().split(",")) >= set(C3_TABLES)


def test_trail_logs_matches_the_contract() -> None:
    table = db.metadata.tables["trail_logs"]

    assert contract.columns(table) == {
        "id": IDENTITY,
        "user_id": "INTEGER NOT NULL",
        "trail_id": "INTEGER NOT NULL",
        "traversed_on": "DATE NOT NULL",
        "duration_min": "INTEGER NOT NULL",
        "distance_km": "NUMERIC(6, 2) NOT NULL",
        "weather_condition": "VARCHAR(16) NOT NULL",
        "image_url": "VARCHAR(512)",
        "created_at": TIMESTAMP_NOW,
        "updated_at": TIMESTAMP_NOW,
    }
    assert contract.primary_key(table) == ("pk_trail_logs", ["id"])
    assert not table.c.id.nullable  # the DDL of an identity column leaves NOT NULL implicit
    assert contract.foreign_keys(table) == {
        "user_id": ("users.id", "CASCADE"),
        "trail_id": ("trails.id", "CASCADE"),
    }
    assert contract.checks(table) == {
        "ck_trail_logs_duration_min": "duration_min BETWEEN 1 AND 10080",
        "ck_trail_logs_distance_km": "distance_km > 0 AND distance_km <= 1000",
        "ck_trail_logs_weather_condition": "weather_condition IN ('sunny', 'cloudy', 'rain', 'snow', 'fog')",
    }
    assert contract.uniques(table) == {}
    assert contract.indexes(table) == {
        "ix_trail_logs_trail_record": "(trail_id, duration_min, traversed_on, id)",
        "ix_trail_logs_trail_date": "(trail_id, traversed_on DESC, id DESC)",
        "ix_trail_logs_user_trail": "(user_id, trail_id)",
    }
    assert table.c.updated_at.onupdate is not None


def test_follows_matches_the_contract() -> None:
    table = db.metadata.tables["follows"]

    assert contract.columns(table) == {
        "user_id": "INTEGER NOT NULL",
        "trail_id": "INTEGER NOT NULL",
        "created_at": TIMESTAMP_NOW,
    }
    assert contract.primary_key(table) == ("pk_follows", ["user_id", "trail_id"])
    assert contract.foreign_keys(table) == {
        "user_id": ("users.id", "CASCADE"),
        "trail_id": ("trails.id", "CASCADE"),
    }
    assert contract.checks(table) == {}
    assert contract.uniques(table) == {}
    assert contract.indexes(table) == {"ix_follows_trail_id": "(trail_id)"}


@pytest.fixture
def database(integration_app: Flask) -> Iterator[C3Database]:
    with c3_database(db.engine) as c3:
        c3.insert("users", id=1)
        c3.insert("trails", id=1)
        yield c3


def log_values(**overrides: Any) -> dict[str, Any]:
    return {
        "user_id": 1,
        "trail_id": 1,
        "traversed_on": date(2026, 6, 1),
        "duration_min": 90,
        "distance_km": Decimal("7.50"),
        "weather_condition": WeatherCondition.SUNNY,
        **overrides,
    }


@pytest.mark.integration
def test_database_has_the_contract_names_and_descending_indexes(database: C3Database) -> None:
    constraints = database.catalog(
        "SELECT c.conname FROM pg_constraint c JOIN pg_namespace n ON n.oid = c.connamespace "
        "JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE n.nspname = :schema AND t.relname NOT IN ('users', 'trails') AND c.contype IN ('c', 'p', 'u')"
    )
    definitions = database.catalog("SELECT indexdef FROM pg_indexes WHERE schemaname = :schema")

    assert set(constraints) == {
        "pk_trail_logs",
        "ck_trail_logs_duration_min",
        "ck_trail_logs_distance_km",
        "ck_trail_logs_weather_condition",
        "pk_follows",
        "pk_notifications",
        "uq_notifications_user_event_key",
        "ck_notifications_type",
        "ck_notifications_read_state",
        "pk_reports",
        "uq_reports_job_id",
        "ck_reports_status",
        "ck_reports_content_when_done",
    }
    for expected in (
        "(trail_id, traversed_on DESC, id DESC)",
        "(user_id, is_read, created_at DESC)",
        "(created_by, created_at DESC)",
    ):
        assert any(definition.endswith(expected) for definition in definitions), expected


@pytest.mark.integration
def test_trail_log_defaults_and_update_timestamp(database: C3Database) -> None:
    created = database.insert("trail_logs", **log_values())
    updated = database.update("trail_logs", created["id"], duration_min=95)

    assert created["id"] >= 1
    assert created["image_url"] is None
    assert created["created_at"].tzinfo is not None
    assert created["updated_at"] == created["created_at"]
    assert updated["created_at"] == created["created_at"]
    assert updated["updated_at"] > created["updated_at"]


@pytest.mark.integration
@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("duration_min", 1),
        ("duration_min", 10080),
        ("distance_km", Decimal("0.01")),
        ("distance_km", Decimal("1000.00")),
        *[("weather_condition", condition.value) for condition in WeatherCondition],
    ],
)
def test_trail_log_accepts_boundary_values(database: C3Database, column: str, value: object) -> None:
    assert database.insert("trail_logs", **log_values(**{column: value}))[column] == value


@pytest.mark.integration
@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("duration_min", 0),
        ("duration_min", 10081),
        ("distance_km", Decimal("0")),
        ("distance_km", Decimal("-1")),
        ("distance_km", Decimal("1000.01")),
        ("weather_condition", "hail"),
        ("weather_condition", "Sunny"),
    ],
)
def test_trail_log_rejects_bad_values(database: C3Database, column: str, value: object) -> None:
    with violates(f"ck_trail_logs_{column}"):
        database.insert("trail_logs", **log_values(**{column: value}))


@pytest.mark.integration
def test_follow_is_unique_per_user_and_trail(database: C3Database) -> None:
    database.insert("trails", id=2)
    first = database.insert("follows", user_id=1, trail_id=1)
    database.insert("follows", user_id=1, trail_id=2)

    assert first["created_at"].tzinfo is not None
    with violates("pk_follows"):
        database.insert("follows", user_id=1, trail_id=1)


@pytest.mark.integration
@pytest.mark.parametrize("parent", ["users", "trails"])
def test_deleting_a_parent_cascades_to_logs_and_follows(database: C3Database, parent: str) -> None:
    database.insert("trail_logs", **log_values())
    database.insert("follows", user_id=1, trail_id=1)

    database.delete(parent, 1)

    assert database.rows("trail_logs") == []
    assert database.rows("follows") == []
