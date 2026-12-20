"""Routes of the reports module: admin statistics and PDF reports (api/reports.md). Owner: C3 Nikola.

Stub blueprint from the engine skeleton (T-0.3, decisions P3 and P10). From its merge on this file belongs to the
module owner, who adds the routes here; the factory already registers ``bp``.
"""

from flask import Blueprint

# Imported so that create_app() registers the module's tables in db.metadata, where Alembic looks for them.
from app.reports import models  # noqa: F401

bp = Blueprint("reports", __name__, url_prefix="/api")
