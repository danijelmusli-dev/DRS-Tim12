"""Routes of the notifications module: notification list and read state (api/notifications.md). Owner: C3 Nikola.

Stub blueprint from the engine skeleton (T-0.3, decisions P3 and P10). From its merge on this file belongs to the
module owner, who adds the routes here; the factory already registers ``bp``.
"""

from flask import Blueprint

# Imported for its side effect: it registers C3's Socket.IO handlers. The factory imports every blueprint, so this
# happens before ``create_app`` binds Socket.IO, without changing the factory (owner C4).
from app.realtime import handlers  # noqa: F401

bp = Blueprint("notifications", __name__, url_prefix="/api")
