"""Flask application factory (owner C4).

``create_app`` is the only place that wires the app together: settings, extensions, error handlers and every module's
blueprint (decision P3, so nobody edits this file to add a module).
"""

import logging
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Final

from flask import Flask

from app.blueprints import register_blueprints
from app.common.errors import register_error_handlers
from app.config import Settings, load_settings
from app.extensions import cors, db, jwt, migrate, socketio
from app.infra.redis import init_redis
from app.models import register_models
from app.realtime import handlers  # noqa: F401  (registers the Socket.IO handlers)
from app.realtime.events import SOCKETIO_CHANNEL

MIGRATIONS_DIR: Final = Path(__file__).resolve().parent.parent / "migrations"
SETTINGS_KEY: Final = "DRS_SETTINGS"


def create_app(settings: Settings | None = None, env: Mapping[str, str] | None = None) -> Flask:
    """Build the Engine app.

    Args:
        settings: ready settings (tests); when omitted they are loaded from ``env``.
        env: environment mapping; defaults to ``os.environ``.

    Raises:
        app.config.ConfigError: a required variable is missing or a value is invalid. The app never starts half
            configured.
    """
    if settings is None:
        settings = load_settings(os.environ if env is None else env)
    register_models()  # every table in db.metadata before migrations or queries (T-0.12)

    app = Flask(__name__, static_folder=None)  # the API serves no static files; nginx serves the client
    app.config.update(settings.to_flask_config())
    app.config[SETTINGS_KEY] = settings
    _configure_logging(app, settings.log_level)

    db.init_app(app)
    migrate.init_app(app, db, directory=str(MIGRATIONS_DIR))
    jwt.init_app(app)
    cors.init_app(app, resources={r"/api/*": {"origins": list(settings.cors_origins)}})
    socketio.init_app(
        app,
        message_queue=settings.redis_url,
        channel=SOCKETIO_CHANNEL,
        cors_allowed_origins=list(settings.cors_origins),
        async_mode=settings.socketio_async_mode,
    )
    init_redis(settings.redis_url)

    register_error_handlers(app)
    register_blueprints(app)
    return app


def get_settings(app: Flask) -> Settings:
    """The ``Settings`` object the app was built with."""
    settings: Settings = app.config[SETTINGS_KEY]
    return settings


LOG_FORMAT: Final = "%(asctime)s %(levelname)s %(name)s: %(message)s"
LOGGED_PACKAGES: Final = ("app", "workers")  # loggers that follow LOG_LEVEL


def _configure_logging(app: Flask, level: str) -> None:
    """Send the ``app.*`` and ``workers.*`` loggers to stderr at ``LOG_LEVEL`` (Docker collects stderr).

    ``basicConfig`` only adds a handler when the root logger has none, so it never doubles handlers that a test runner
    or Gunicorn already installed.
    """
    logging.basicConfig(format=LOG_FORMAT)
    for package in LOGGED_PACKAGES:
        logging.getLogger(package).setLevel(level)
    app.logger.setLevel(level)
