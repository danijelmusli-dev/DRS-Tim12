"""``GET /api/health``: is the Engine up and can it reach PostgreSQL and Redis? Used by Docker healthchecks (T-0.4).

No authentication: it reveals nothing beyond "ok" / "unavailable".
"""

import logging

from flask import Blueprint, Response
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.common.errors import ServiceUnavailable, error_response
from app.common.responses import success
from app.extensions import db
from app.infra.redis import get_redis

logger = logging.getLogger(__name__)

bp = Blueprint("health", __name__, url_prefix="/api")

OK = "ok"


def _database_ok() -> bool:
    try:
        db.session.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        db.session.rollback()
        logger.warning("Health check: database unavailable: %s", error)
        return False
    return True


def _redis_ok() -> bool:
    try:
        get_redis().ping()
    except RedisError as error:
        logger.warning("Health check: Redis unavailable: %s", error)
        return False
    return True


@bp.get("/health")
def health() -> tuple[Response, int]:
    """200 ``{"data": {"db": "ok", "redis": "ok"}}``, or 503 ``SERVICE_UNAVAILABLE`` if either check fails."""
    database_ok = _database_ok()
    redis_ok = _redis_ok()
    if database_ok and redis_ok:
        return success({"db": OK, "redis": OK})
    return error_response(ServiceUnavailable())
