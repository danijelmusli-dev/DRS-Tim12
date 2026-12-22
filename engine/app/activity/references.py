"""Checks shared by the traversal log and the follow services: does the trail exist, and what a failed foreign key means.

A trail or an account can be deleted while a request runs. The write then fails on a foreign key, and that must become
404 (trail) or 401 (account), never 500.
"""

from typing import Final

from sqlalchemy.exc import IntegrityError

from app.activity.schemas import MAX_DATABASE_ID
from app.common.errors import NotFound, Unauthorized
from app.extensions import db
from app.trails.models import Trail

FOREIGN_KEY_VIOLATION: Final = "23503"  # PostgreSQL SQLSTATE
TRAIL_NOT_FOUND: Final = "Trail not found."


def ensure_trail_exists(trail_id: int) -> None:
    """Raises:
    NotFound: there is no such trail.
    """
    # An id beyond the 32-bit column cannot exist; asking the database would be an error, not a "not found".
    if trail_id > MAX_DATABASE_ID or db.session.scalar(db.select(Trail.id).where(Trail.id == trail_id)) is None:
        raise NotFound(TRAIL_NOT_FOUND)


def is_foreign_key_violation(error: IntegrityError) -> bool:
    return getattr(error.orig, "sqlstate", None) == FOREIGN_KEY_VIOLATION


def vanished_parent(trail_id: int) -> NotFound | Unauthorized:
    """The error for a failed foreign key: the trail or the account was deleted while the request ran.

    Call it after the session was rolled back.
    """
    trail_exists = db.session.scalar(db.select(Trail.id).where(Trail.id == trail_id)) is not None
    return Unauthorized() if trail_exists else NotFound(TRAIL_NOT_FOUND)
