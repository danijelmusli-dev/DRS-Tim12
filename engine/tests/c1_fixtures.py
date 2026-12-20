"""Fixture for tests that need the users tables in a real PostgreSQL (shared by tests/users and tests/auth).

Import it in a ``conftest.py``: ``from tests.c1_fixtures import users_db  # noqa: F401``.
"""

from collections.abc import Iterator

import pytest
from flask import Flask
from sqlalchemy import Table

from app.extensions import db
from app.uploads import models as upload_models  # noqa: F401  (registers the tables on the metadata)
from app.users import models  # noqa: F401

# Only the tables C1 owns (role_requests and images reference users). The initial Alembic migration (T-0.11) creates
# the full schema; these tests do not depend on it.
USER_TABLES: list[Table] = [
    db.metadata.tables["users"],
    db.metadata.tables["role_requests"],
    db.metadata.tables["images"],
]


@pytest.fixture
def users_db(integration_app: Flask) -> Iterator[Flask]:
    """``integration_app`` with empty ``users``, ``role_requests`` and ``images`` tables, dropped again afterwards."""
    db.metadata.drop_all(db.engine, tables=USER_TABLES)
    db.metadata.create_all(db.engine, tables=USER_TABLES)
    yield integration_app
    db.session.remove()
    db.metadata.drop_all(db.engine, tables=USER_TABLES)
