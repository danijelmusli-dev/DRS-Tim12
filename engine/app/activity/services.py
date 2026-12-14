"""Activity services used by other modules (docs/contracts/module-interfaces.md, C3).

STUB (T-1.1): ``get_followed_trails`` returns an empty list until the follows model exists.
"""

import logging

from app.activity.types import FollowedTrail

logger = logging.getLogger(__name__)


def get_followed_trails() -> list[FollowedTrail]:
    """Return every trail that has at least one follower, with its peak coordinates (for the storm worker, REQ-45).

    Returns:
        List ordered by ``trail_id``; empty list when nobody follows anything. Coordinates are returned as stored
        (not rounded); grouping by rounded coordinates is the caller's job (C4).

    Raises:
        sqlalchemy.exc.OperationalError: database unavailable (the storm worker skips the cycle).

    Idempotency: read-only.
    """
    # STUB (T-1.1): replaced in T-1.2 when the follows model and C2's trails table (peak_lat, peak_lon) exist.
    logger.debug("activity stub: get_followed_trails returns no trails")
    return []
