"""Social services used by other modules (docs/contracts/module-interfaces.md, C2).

The functions for other modules are still stubs (T-0.8): they return empty results and touch neither the database
nor Redis. ``get_trail_social`` and ``get_comment_image_urls`` are used by the trails module and are real.
"""

import logging
from collections.abc import Collection
from typing import Final

from sqlalchemy import func

from app.extensions import db
from app.social.models import Comment, Favorite, Rating
from app.social.types import AuthorStats, TopAuthor, TrailCounts, TrailSocial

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


def get_trail_social(trail_id: int, user_id: int) -> TrailSocial:
    """Average rating (2 decimals), counts and the user's own rating and favorite mark for one trail."""
    ratings = Rating.trail_id == trail_id
    favorites = Favorite.trail_id == trail_id
    row = db.session.execute(
        db.select(
            db.select(func.round(func.avg(Rating.value), 2)).where(ratings).scalar_subquery(),
            db.select(func.count()).select_from(Rating).where(ratings).scalar_subquery(),
            db.select(func.count()).select_from(Favorite).where(favorites).scalar_subquery(),
            db.select(Rating.value).where(ratings, Rating.user_id == user_id).scalar_subquery(),
            db.select(Favorite.user_id).where(favorites, Favorite.user_id == user_id).exists(),
        )
    ).one()
    average, rating_count, favorites_count, my_rating, is_favorite = row
    return TrailSocial(
        avg_rating=None if average is None else float(average),
        rating_count=rating_count,
        favorites_count=favorites_count,
        my_rating=my_rating,
        is_favorite=is_favorite,
    )


def get_trail_counts(trail_ids: Collection[int]) -> dict[int, TrailCounts]:
    """Average rating (2 decimals) and counts for many trails with two queries; every id is in the result."""
    ids = list(trail_ids)
    ratings = {
        trail_id: (None if average is None else float(average), count)
        for trail_id, average, count in db.session.execute(
            db.select(Rating.trail_id, func.round(func.avg(Rating.value), 2), func.count())
            .where(Rating.trail_id.in_(ids))
            .group_by(Rating.trail_id)
        )
    }
    favorites = dict(
        db.session.execute(
            db.select(Favorite.trail_id, func.count()).where(Favorite.trail_id.in_(ids)).group_by(Favorite.trail_id)
        )
        .tuples()
        .all()  # a list: dict() of a Result itself would read it as a mapping (it has keys())
    )
    return {
        trail_id: TrailCounts(
            avg_rating=ratings.get(trail_id, (None, 0))[0],
            rating_count=ratings.get(trail_id, (None, 0))[1],
            favorites_count=favorites.get(trail_id, 0),
        )
        for trail_id in ids
    }


def get_comment_image_urls(trail_id: int) -> list[str]:
    """Image URLs of the trail's comments, read before the trail (and with it the comments) is deleted."""
    urls = db.session.scalars(
        db.select(Comment.image_url).where(Comment.trail_id == trail_id, Comment.image_url.is_not(None))
    )
    return [url for url in urls if url is not None]
