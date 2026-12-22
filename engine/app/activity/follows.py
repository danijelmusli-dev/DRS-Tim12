"""Following trails (docs/contracts/api/activity.md; REQ-33) and ``get_followed_trails`` for the storm worker (REQ-45).

Every logged-in user may follow any trail, the author of the trail included (decision K1). Following and unfollowing
are idempotent. ``get_followed_trails`` is imported from ``app.activity.services``, where C4 expects it.
"""

from collections.abc import Sequence

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError

from app.activity.models import Follow
from app.activity.references import ensure_trail_exists, is_foreign_key_violation, vanished_parent
from app.activity.types import FollowedEntry, FollowedTrail, FollowState
from app.common.pagination import PageMeta, PageParams, paginate
from app.extensions import db
from app.trails.models import Trail


def _state(user_id: int, trail_id: int) -> FollowState:
    """Read after the write, so a repeated call or a parallel request shows the real numbers."""
    follower_count = db.session.scalar(db.select(func.count()).select_from(Follow).where(Follow.trail_id == trail_id))
    is_following = db.session.get(Follow, (user_id, trail_id)) is not None
    return FollowState(trail_id, is_following, follower_count or 0)


def follow_trail(user_id: int, trail_id: int) -> FollowState:
    """Follow the trail. Following again changes nothing, ``created_at`` included.

    One ``INSERT ... ON CONFLICT DO NOTHING``, not "check, then insert": two parallel requests leave one row and no error.

    Raises:
        NotFound: no such trail (also when it is deleted while the request runs).
        Unauthorized: the account was deleted while the request runs.
    """
    ensure_trail_exists(trail_id)
    try:
        db.session.execute(pg_insert(Follow).values(user_id=user_id, trail_id=trail_id).on_conflict_do_nothing())
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        if not is_foreign_key_violation(error):
            raise
        raise vanished_parent(trail_id) from None
    except Exception:
        db.session.rollback()
        raise
    return _state(user_id, trail_id)


def unfollow_trail(user_id: int, trail_id: int) -> FollowState:
    """Stop following the trail. Does nothing when the user did not follow it.

    Raises:
        NotFound: no such trail.
    """
    ensure_trail_exists(trail_id)
    try:
        db.session.execute(db.delete(Follow).where(Follow.user_id == user_id, Follow.trail_id == trail_id))
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return _state(user_id, trail_id)


def get_follow_state(user_id: int, trail_id: int) -> FollowState:
    """Whether the user follows the trail and how many users follow it (never who).

    Raises:
        NotFound: no such trail.
    """
    ensure_trail_exists(trail_id)
    return _state(user_id, trail_id)


def _entries(follows: Sequence[Follow]) -> list[FollowedEntry]:
    """The follows with the trail names, with one more query however many there are."""
    if not follows:
        return []
    names = {
        trail.id: trail.name
        for trail in db.session.execute(
            db.select(Trail.id, Trail.name).where(Trail.id.in_({f.trail_id for f in follows}))
        )
    }
    return [FollowedEntry(f.trail_id, names[f.trail_id], f.created_at) for f in follows if f.trail_id in names]


def list_followed_by(user_id: int, params: PageParams) -> tuple[list[FollowedEntry], PageMeta]:
    """One page of the trails the user follows, the newest follow first (``trail_id`` breaks a tie)."""
    statement = (
        db.select(Follow).where(Follow.user_id == user_id).order_by(Follow.created_at.desc(), Follow.trail_id.desc())
    )
    follows, meta = paginate(statement, params)
    return _entries(follows), meta


def get_followed_trails() -> list[FollowedTrail]:
    """Return every trail that has at least one follower, with its peak coordinates (for the storm worker, REQ-45).

    Returns:
        List ordered by ``trail_id``; empty list when nobody follows anything. Coordinates are returned as stored
        (not rounded); grouping by rounded coordinates is the caller's job (C4).

    Raises:
        sqlalchemy.exc.OperationalError: database unavailable (the storm worker skips the cycle).

    Idempotency: read-only. One query.
    """
    followers = func.count(Follow.user_id)
    rows = db.session.execute(
        db.select(Trail.id, Trail.name, Trail.peak_lat, Trail.peak_lon, followers)
        .join(Follow, Follow.trail_id == Trail.id)
        .group_by(Trail.id)
        .order_by(Trail.id)
    )
    return [
        FollowedTrail(
            trail_id=trail_id,
            name=name,
            peak_lat=float(peak_lat),
            peak_lon=float(peak_lon),
            follower_count=count,
        )
        for trail_id, name, peak_lat, peak_lon, count in rows
    ]
