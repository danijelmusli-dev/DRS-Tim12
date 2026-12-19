"""Routes of the social module: ratings, comments, favorites, popular trails, top authors (api/social.md).
Owner: C2 Kiki.

Stub blueprint from the engine skeleton (T-0.3, decisions P3 and P10). From its merge on this file belongs to the
module owner, who adds the routes here; the factory already registers ``bp``.
"""

from flask import Blueprint

bp = Blueprint("social", __name__, url_prefix="/api")
