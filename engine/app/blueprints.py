"""Every module's blueprint, registered once by the factory (decision P3).

Each module owns its ``routes.py`` and adds routes to its ``bp``; this list only changes when a new module appears.
All blueprints use the ``/api`` prefix (conventions §1); the full paths are in ``docs/contracts/api/<module>.md``.
"""

from flask import Blueprint, Flask

from app.activity.routes import bp as activity_bp
from app.auth.routes import bp as auth_bp
from app.infra.health import bp as health_bp
from app.notifications.routes import bp as notifications_bp
from app.reports.routes import bp as reports_bp
from app.social.routes import bp as social_bp
from app.trails.routes import bp as trails_bp
from app.uploads.routes import bp as uploads_bp
from app.users.routes import bp as users_bp
from app.weather.routes import bp as weather_bp

BLUEPRINTS: tuple[Blueprint, ...] = (
    health_bp,  # C4
    auth_bp,  # C1
    users_bp,  # C1
    uploads_bp,  # C1
    trails_bp,  # C2
    social_bp,  # C2
    activity_bp,  # C3
    notifications_bp,  # C3
    reports_bp,  # C3
    weather_bp,  # C4
)


def register_blueprints(app: Flask) -> None:
    for blueprint in BLUEPRINTS:
        app.register_blueprint(blueprint)
