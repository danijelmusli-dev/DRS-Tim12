"""Shared test fixtures (owner C4).

Two kinds of tests:

* unit tests use ``app`` / ``client``: the app points at addresses that are never contacted;
* integration tests (``@pytest.mark.integration``) use ``integration_app`` / ``integration_client`` with a real
  PostgreSQL and Redis from ``TEST_DATABASE_URL`` and ``TEST_REDIS_URL``. Without them the tests are skipped locally,
  but they fail in CI (``CI`` set), so a misconfigured pipeline can never pass by skipping. SQLite is never used (REQ-71).
"""

import os
from collections.abc import Iterator
from typing import Final
from urllib.parse import urlsplit

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app.config import Settings, load_settings
from app.extensions import db
from app.factory import create_app
from app.infra.redis import get_redis

# Valid settings that point nowhere: port 1 refuses connections at once, so a test that needs a real service fails
# fast instead of hanging.
UNIT_ENV: Final[dict[str, str]] = {
    "DATABASE_URL": "postgresql://test@127.0.0.1:1/unused",
    "REDIS_URL": "redis://127.0.0.1:1/0",
    "JWT_SECRET_KEY": "unit-test-secret-that-is-long-enough-0123456789",
    "CORS_ORIGINS": "http://localhost:5173",
    "SOCKETIO_ASYNC_MODE": "threading",
}


@pytest.fixture
def unit_env() -> dict[str, str]:
    """A fresh copy of a minimal valid environment; tests may change it."""
    return dict(UNIT_ENV)


@pytest.fixture
def app(unit_env: dict[str, str]) -> Flask:
    return create_app(load_settings(unit_env))


@pytest.fixture
def client(app: Flask) -> FlaskClient:
    return app.test_client()


def _integration_settings() -> Settings:
    database_url = os.environ.get("TEST_DATABASE_URL", "")
    redis_url = os.environ.get("TEST_REDIS_URL", "")
    if not database_url or not redis_url:
        message = "TEST_DATABASE_URL and TEST_REDIS_URL are not set"
        if os.environ.get("CI"):
            pytest.fail(f"{message}; integration tests must run in CI")
        pytest.skip(message)
    if urlsplit(redis_url).path.strip("/") in ("", "0"):
        # The fixtures empty this Redis database before and after every test; never let that hit database 0.
        pytest.fail("TEST_REDIS_URL must name a separate Redis database, e.g. redis://localhost:6379/15")
    return load_settings({**UNIT_ENV, "DATABASE_URL": database_url, "REDIS_URL": redis_url})


@pytest.fixture
def integration_app() -> Iterator[Flask]:
    """App bound to the real test PostgreSQL and Redis. Each test gets an empty Redis database."""
    app = create_app(_integration_settings())
    with app.app_context():
        get_redis().flushdb()
        yield app
        db.session.remove()
        get_redis().flushdb()
        # Each test builds a new app and engine: close its pool now, not at garbage collection (max_connections).
        db.engine.dispose()


@pytest.fixture
def integration_client(integration_app: Flask) -> FlaskClient:
    return integration_app.test_client()
