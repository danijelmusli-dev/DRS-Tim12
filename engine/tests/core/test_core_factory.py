"""Application factory: start-up checks and module wiring (T-0.3, decision P3)."""

import logging

import pytest
from flask import Flask

from app.config import ConfigError
from app.factory import create_app, get_settings

MODULE_BLUEPRINTS = {"health", "auth", "users", "trails", "social", "activity", "notifications", "reports", "weather"}


def test_app_does_not_start_without_jwt_secret(unit_env: dict[str, str]) -> None:
    del unit_env["JWT_SECRET_KEY"]

    with pytest.raises(ConfigError, match="JWT_SECRET_KEY"):
        create_app(env=unit_env)


def test_app_does_not_start_with_an_empty_environment() -> None:
    with pytest.raises(ConfigError):
        create_app(env={})


def test_app_reads_the_given_environment(unit_env: dict[str, str]) -> None:
    app = create_app(env=unit_env)

    assert get_settings(app).cors_origins == ("http://localhost:5173",)
    assert app.config["SQLALCHEMY_DATABASE_URI"].startswith("postgresql+psycopg://")
    assert app.config["JWT_SECRET_KEY"] == unit_env["JWT_SECRET_KEY"]


def test_every_module_blueprint_is_registered_under_api(app: Flask) -> None:
    assert set(app.blueprints) >= MODULE_BLUEPRINTS
    for name in MODULE_BLUEPRINTS:
        assert app.blueprints[name].url_prefix == "/api"


def test_no_static_route(app: Flask) -> None:
    assert all(rule.endpoint != "static" for rule in app.url_map.iter_rules())


def test_extensions_are_bound(app: Flask) -> None:
    for name in ("sqlalchemy", "migrate", "flask-jwt-extended", "socketio"):
        assert name in app.extensions


def test_log_level_applies_to_module_loggers(unit_env: dict[str, str]) -> None:
    unit_env["LOG_LEVEL"] = "INFO"
    create_app(env=unit_env)

    module_logger = logging.getLogger("app.realtime.emit")
    assert module_logger.isEnabledFor(logging.INFO)
    assert not module_logger.isEnabledFor(logging.DEBUG)
    assert logging.getLogger().handlers, "app.* records must reach a handler"


def test_importing_a_module_package_does_not_build_the_app() -> None:
    import app as app_package

    assert not hasattr(app_package, "create_app")
