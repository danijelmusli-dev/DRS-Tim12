"""Read-only trail lookup for ``trail.subscribe``.

Only ``trails.id`` is read (C2's table; CLAUDE.md §5 allows read-only queries on documented columns).
"""

from typing import Final

from sqlalchemy import select

from app.extensions import db
from app.trails.models import Trail

MAX_TRAIL_ID: Final = 2**31 - 1  # trails.id is a PostgreSQL INTEGER


def trail_exists(trail_id: int) -> bool:
    """Whether a trail with this positive id exists.

    Raises:
        sqlalchemy.exc.SQLAlchemyError: the database cannot be queried.
    """
    if trail_id > MAX_TRAIL_ID:
        return False  # the column cannot hold it; asking PostgreSQL would be a range error
    return db.session.execute(select(Trail.id).where(Trail.id == trail_id)).first() is not None
