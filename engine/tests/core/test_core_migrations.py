"""Migrations (T-0.11): one head, the whole schema up and down on PostgreSQL, and no drift between models and migrations."""

from collections.abc import Iterator

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from flask import Flask
from flask_migrate import downgrade, upgrade
from sqlalchemy import inspect, text

from app.extensions import db
from app.factory import MIGRATIONS_DIR
from app.models import register_models

ALEMBIC_TABLE = "alembic_version"


def test_exactly_one_head() -> None:
    heads = ScriptDirectory(str(MIGRATIONS_DIR)).get_heads()

    assert len(heads) == 1, f"Alembic heads {heads}: rebase on origin/main and regenerate the migration (decision P8)"


def _public_tables() -> set[str]:
    return set(inspect(db.engine).get_table_names())


def _empty_schema() -> None:
    """Remove every model table and the Alembic table, whatever an earlier run left behind."""
    register_models()
    db.metadata.drop_all(db.engine)
    with db.engine.begin() as connection:
        connection.execute(text(f"DROP TABLE IF EXISTS {ALEMBIC_TABLE}"))


@pytest.fixture
def migrated(integration_app: Flask) -> Iterator[None]:
    _empty_schema()
    upgrade(directory=str(MIGRATIONS_DIR))
    yield
    downgrade(directory=str(MIGRATIONS_DIR), revision="base")
    _empty_schema()


@pytest.mark.integration
@pytest.mark.usefixtures("migrated")
def test_upgrade_creates_every_model_table() -> None:
    assert _public_tables() >= set(db.metadata.tables) | {ALEMBIC_TABLE}


@pytest.mark.integration
@pytest.mark.usefixtures("migrated")
def test_models_and_migrations_do_not_drift() -> None:
    with db.engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True, "compare_server_default": True})
        differences = compare_metadata(context, db.metadata)

    assert differences == [], (
        "the models differ from the migrations: run `flask db migrate -m ...` after rebasing on origin/main"
    )


@pytest.mark.integration
@pytest.mark.usefixtures("migrated")
def test_downgrade_to_base_removes_every_table() -> None:
    downgrade(directory=str(MIGRATIONS_DIR), revision="base")

    assert _public_tables() <= {ALEMBIC_TABLE}

    upgrade(directory=str(MIGRATIONS_DIR))  # back to head, so the fixture's teardown has something to downgrade
