"""Routes of the weather module: weather at a trail's peak (api/weather.md). Owner: C4 Vuk."""

from flask import Blueprint, Response

from app.auth.decorators import login_required
from app.common.errors import NotFound
from app.common.responses import success
from app.extensions import db
from app.trails.models import Trail
from app.weather.services import get_weather

bp = Blueprint("weather", __name__, url_prefix="/api")

# Ids are PostgreSQL INTEGER: a larger one cannot exist, and the query would fail instead of finding nothing.
MAX_ID = 2**31 - 1
TRAIL_NOT_FOUND = "Trail not found."


@bp.get("/trails/<int:trail_id>/weather")
@login_required
def trail_weather(trail_id: int) -> tuple[Response, int]:
    """Conditions at the trail's peak (REQ-35 – REQ-44). The weather API never causes an error response (REQ-44)."""
    peak = None
    if trail_id <= MAX_ID:
        # Read-only query on C2's documented columns (CLAUDE.md §5, db-schema.md).
        peak = db.session.execute(db.select(Trail.peak_lat, Trail.peak_lon).where(Trail.id == trail_id)).one_or_none()
    # End the read-only transaction before the weather call: it can take up to WEATHER_TIMEOUT_S, and the database
    # connection should go back to the pool instead of waiting for Open-Meteo.
    db.session.rollback()
    if peak is None:
        raise NotFound(TRAIL_NOT_FOUND)
    return success({"trail_id": trail_id, **get_weather(peak.peak_lat, peak.peak_lon)})
