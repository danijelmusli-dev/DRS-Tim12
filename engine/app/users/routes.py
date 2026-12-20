"""Routes of the users module: profile, admin users and author requests (api/users.md). Owner: C1 Musli.

Stub blueprint from the engine skeleton (T-0.3, decisions P3 and P10). From its merge on this file belongs to the
module owner, who adds the routes here; the factory already registers ``bp``.
"""

from flask import Blueprint

bp = Blueprint("users", __name__, url_prefix="/api")
