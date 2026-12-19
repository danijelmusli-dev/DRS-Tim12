"""Routes of the notifications module: notification list and read state (api/notifications.md). Owner: C3 Nikola.

Stub blueprint from the engine skeleton (T-0.3, decisions P3 and P10). From its merge on this file belongs to the
module owner, who adds the routes here; the factory already registers ``bp``.
"""

from flask import Blueprint

bp = Blueprint("notifications", __name__, url_prefix="/api")
