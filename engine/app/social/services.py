"""Social services used by other modules (docs/contracts/module-interfaces.md, C2).

STUB (T-0.8): the functions return empty results and touch neither the database nor Redis.
"""

import logging
from typing import Final

from app.social.types import AuthorStats, TopAuthor

logger = logging.getLogger(__name__)

MAX_TOP_AUTHORS: Final = 50


def get_top_authors(limit: int) -> list[TopAuthor]:
    """Return the best rated authors (REQ-56, REQ-58).

    Args:
        limit: how many authors, 1 – 50.

    Returns:
        At most ``limit`` authors ordered by average rating, then number of ratings (both descending), then author id
        (decision O2). Authors without ratings are left out; empty list when nobody was rated. Cached in
        ``cache:authors:top``.

    Raises:
        ValueError: ``limit`` out of range.
        sqlalchemy.exc.OperationalError: database unavailable. A Redis error is logged and the database is used.

    Idempotency: read-only (read-through cache).
    """
    if not 1 <= limit <= MAX_TOP_AUTHORS:
        raise ValueError(f"limit must be between 1 and {MAX_TOP_AUTHORS}, got {limit}")
    # STUB (T-0.8): replaced in T-3.2 when the ratings model exists.
    logger.debug("social stub: get_top_authors returns no authors")
    return []


def get_author_stats(author_id: int) -> AuthorStats | None:
    """Statistics for the author profile page (REQ-54).

    Returns:
        ``None`` when the user does not exist or does not have the role ``author``. ``trails`` holds all trails of the
        author, newest first (not paginated). Not cached.

    Raises:
        sqlalchemy.exc.OperationalError: database unavailable.

    Idempotency: read-only.
    """
    # STUB (T-0.8): replaced in T-3.2 when the trails and ratings models exist.
    logger.debug("social stub: get_author_stats returns no statistics")
    return None


def invalidate_trail_caches() -> None:
    """Delete ``cache:trails:popular`` and ``cache:authors:top`` (REQ-60).

    C2 calls it after every change of a trail, rating or favorite. C1 calls it after deleting a user (REQ-16), because
    the database cascade removes trails, ratings and favorites without passing through C2's services (decision W5).

    Raises:
        Nothing. A Redis error is logged; the entries then expire by TTL.

    Idempotency: yes (deleting a missing key is a no-op).
    """
    # STUB (T-0.8): replaced in T-3.1 when the caches exist.
    logger.info("social stub: invalidate trail caches")
