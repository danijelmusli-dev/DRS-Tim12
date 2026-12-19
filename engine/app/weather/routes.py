"""Routes of the weather module: weather at a trail's peak (api/weather.md). Owner: C4 Vuk.

Stub blueprint from the engine skeleton (T-0.3, decisions P3 and P10). From its merge on this file belongs to the
module owner, who adds the routes here; the factory already registers ``bp``.
"""

from flask import Blueprint

bp = Blueprint("weather", __name__, url_prefix="/api")
