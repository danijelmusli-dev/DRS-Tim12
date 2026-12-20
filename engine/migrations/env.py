"""Alembic environment (Flask-Migrate). Owner: C4.

``target_metadata`` is ``db.metadata`` with every model registered by ``register_models`` (T-0.12), so
``flask --app app.factory:create_app db migrate`` compares the database with all tables of all modules.
Migrations: rebase on ``origin/main`` first; one migration per PR; one Alembic head (CLAUDE.md §5, decision P8).
"""

import logging
from logging.config import fileConfig
from typing import Any

from alembic import context
from flask import current_app

from app.extensions import db
from app.models import register_models

config = context.config
if config.config_file_name is not None:
    # Keep the app's loggers alive: fileConfig() disables every existing logger by default, which silences the app.*
    # loggers for the rest of the process after a migration runs in it (tests, `flask db upgrade` in a shell).
    fileConfig(config.config_file_name, disable_existing_loggers=False)
logger = logging.getLogger("alembic.env")

register_models()
target_metadata = db.metadata

# Autogenerate also compares column types and server defaults, not only tables and columns.
COMPARE_OPTIONS: dict[str, Any] = {"compare_type": True, "compare_server_default": True}


def _engine_url() -> str:
    return db.engine.url.render_as_string(hide_password=False).replace("%", "%%")


config.set_main_option("sqlalchemy.url", _engine_url())


def run_migrations_offline() -> None:
    """Emit SQL to stdout without a database connection (``flask db upgrade --sql``)."""
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        **COMPARE_OPTIONS,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against the database of the current app."""

    def skip_empty_autogenerate(_context: Any, _revision: Any, directives: list[Any]) -> None:
        # `flask db migrate` with no model changes must not create an empty revision.
        if getattr(config.cmd_opts, "autogenerate", False) and directives[0].upgrade_ops.is_empty():
            directives[:] = []
            logger.info("No changes in schema detected.")

    configure_args = dict(current_app.extensions["migrate"].configure_args)
    configure_args.setdefault("process_revision_directives", skip_empty_autogenerate)

    with db.engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            **{**COMPARE_OPTIONS, **configure_args},
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
