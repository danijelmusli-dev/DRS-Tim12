"""Model registry (T-0.12): every module's models.py is imported, so Alembic sees all tables."""

import sys
from pathlib import Path

import pytest
from alembic.script import ScriptDirectory
from flask import Flask
from flask_migrate import upgrade
from sqlalchemy import inspect, text

from app.extensions import db
from app.factory import MIGRATIONS_DIR
from app.models import model_module_names, register_models

APP_DIR = Path(__file__).resolve().parents[2] / "app"


def test_registry_finds_every_models_file() -> None:
    on_disk = sorted(f"app.{path.parent.name}.models" for path in APP_DIR.glob("*/models.py"))

    assert model_module_names() == on_disk


def test_registry_ignores_packages_without_models() -> None:
    assert "app.common.models" not in model_module_names()
    assert "app.models" not in model_module_names()


@pytest.mark.usefixtures("app")
def test_create_app_registers_every_models_module() -> None:
    for name in model_module_names():
        assert name in sys.modules


@pytest.mark.usefixtures("app")
def test_every_model_uses_the_shared_metadata() -> None:
    for module in register_models():
        for value in vars(module).values():
            table = getattr(value, "__table__", None)
            if table is not None:
                assert table.metadata is db.metadata, f"{value} must inherit from db.Model"


def test_migrations_have_at_most_one_head() -> None:
    heads = ScriptDirectory(str(MIGRATIONS_DIR)).get_heads()

    assert len(heads) <= 1, f"several Alembic heads {heads}: rebase and regenerate the migration (decision P8)"


@pytest.mark.integration
def test_upgrade_head_runs_on_postgres(integration_app: Flask) -> None:
    with db.engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS alembic_version"))

    upgrade(directory=str(MIGRATIONS_DIR))

    assert "alembic_version" in inspect(db.engine).get_table_names()
    with db.engine.begin() as connection:
        connection.execute(text("DROP TABLE alembic_version"))
