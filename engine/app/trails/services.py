"""Trail create, read, update and delete (REQ-22 – REQ-25). Owner: C2 Kiki.

Ownership is checked here: only the author who published a trail may change or delete it (REQ-25). Images live behind
C1's ``upload_image`` / ``delete_image``; an image is removed only after the row that showed it was committed.
"""

import logging
from dataclasses import dataclass
from typing import Final

from sqlalchemy import func
from sqlalchemy.orm import joinedload
from werkzeug.datastructures import FileStorage

from app.common.errors import Forbidden, NotFound, ValidationFailed
from app.common.pagination import PageMeta, PageParams, SortSpec, paginate
from app.extensions import db
from app.social import services as social_services
from app.social.types import TrailCounts
from app.trails.models import Massif, Tag, Trail, TrailSection
from app.trails.schemas import TrailFilters, TrailInput
from app.trails.types import TagCode
from app.uploads.services import delete_image, upload_image
from app.users.models import User

logger = logging.getLogger(__name__)


def list_massifs() -> list[Massif]:
    return list(db.session.scalars(db.select(Massif).order_by(Massif.name)))


def get_trail(trail_id: int) -> Trail:
    """The trail with this id.

    Raises:
        NotFound: there is none.
    """
    trail: Trail | None = db.session.get(Trail, trail_id)
    if trail is None:
        raise NotFound("Trail not found.")
    return trail


LIST_SORT_FIELDS: Final = ("name", "created_at")
DEFAULT_LIST_SORT: Final = "-created_at"
LIKE_ESCAPE: Final = "\\"


@dataclass(frozen=True, slots=True)
class TrailListRow:
    trail: Trail
    author: User
    counts: TrailCounts


def _like_pattern(text: str) -> str:
    """``text`` as a "contains" pattern in which ``%``, ``_`` and ``\\`` match themselves."""
    escaped = text.replace(LIKE_ESCAPE, LIKE_ESCAPE * 2).replace("%", f"{LIKE_ESCAPE}%").replace("_", f"{LIKE_ESCAPE}_")
    return f"%{escaped}%"


def list_trails(filters: TrailFilters, sort: SortSpec, params: PageParams) -> tuple[list[TrailListRow], PageMeta]:
    """One page of trails matching all filters (AND), with their authors and rating counts (REQ-23).

    The id is the last sort key, in the same direction, so trails with equal names or times keep a stable order and
    no page repeats or skips a trail.
    """
    statement = db.select(Trail).options(joinedload(Trail.massif))
    if filters.q is not None:
        statement = statement.where(Trail.name.ilike(_like_pattern(filters.q), escape=LIKE_ESCAPE))
    if filters.massif_id is not None:
        statement = statement.where(Trail.massif_id == filters.massif_id)
    if filters.difficulty is not None:
        statement = statement.where(Trail.difficulty == filters.difficulty)
    if filters.trail_type is not None:
        statement = statement.where(Trail.trail_type == filters.trail_type)
    column = Trail.name if sort.field == "name" else Trail.created_at
    ordering = (column.desc(), Trail.id.desc()) if sort.descending else (column.asc(), Trail.id.asc())
    trails, meta = paginate(statement.order_by(*ordering), params)
    authors = {
        user.id: user
        for user in db.session.scalars(db.select(User).where(User.id.in_({trail.author_id for trail in trails})))
    }
    counts = social_services.get_trail_counts([trail.id for trail in trails])
    return [TrailListRow(trail, authors[trail.author_id], counts[trail.id]) for trail in trails], meta


def get_owned_trail(trail_id: int, author_id: int, *, lock: bool = False) -> Trail:
    """The trail, if ``author_id`` published it. ``lock`` holds the row until the transaction ends.

    Raises:
        NotFound: no such trail.
        Forbidden: another author published it.
    """
    if lock:
        trail: Trail | None = db.session.get(Trail, trail_id, with_for_update=True, populate_existing=True)
        if trail is None:
            raise NotFound("Trail not found.")
    else:
        trail = get_trail(trail_id)
    if trail.author_id != author_id:
        raise Forbidden
    return trail


def get_trail_author(trail: Trail) -> User:
    """The author of the trail (read-only use of C1's columns). The foreign key guarantees that the row exists."""
    return db.session.get_one(User, trail.author_id)


def create_trail(author_id: int, data: TrailInput) -> Trail:
    trail = Trail(author_id=author_id)
    _apply(trail, data)
    db.session.add(trail)
    db.session.commit()
    social_services.invalidate_trail_caches()
    return trail


def update_trail(trail_id: int, author_id: int, data: TrailInput) -> Trail:
    """Replace every field of the trail, including its sections and tags."""
    trail = get_owned_trail(trail_id, author_id, lock=True)
    # A moved peak must also invalidate the weather cache of the old and new location (REQ-62). C4's
    # invalidate_weather_cache does not exist yet, so the call is added here in T-2.9.
    _apply(trail, data)
    trail.updated_at = func.now()  # also when only the sections or the tags changed
    db.session.commit()
    social_services.invalidate_trail_caches()
    return trail


def delete_trail(trail_id: int, author_id: int) -> None:
    """Delete the trail; the database cascades to everything that belongs to it, images are removed afterwards."""
    trail = get_owned_trail(trail_id, author_id, lock=True)
    # Read before the delete: the cascade removes the comment rows without passing through any service.
    # Traversal log images are added here when C3 provides get_trail_log_image_urls (T-2.10).
    image_urls = social_services.get_comment_image_urls(trail_id)
    if trail.image_url is not None:
        image_urls.append(trail.image_url)
    db.session.delete(trail)
    db.session.commit()
    for url in image_urls:
        _discard_image(url)
    social_services.invalidate_trail_caches()


def set_trail_image(trail_id: int, author_id: int, file: FileStorage) -> str:
    """Store ``file`` as the image of the trail, replacing the previous one, and return its URL."""
    get_owned_trail(trail_id, author_id)  # before any byte is stored
    url = upload_image(file, owner_id=author_id)
    try:
        trail = get_owned_trail(trail_id, author_id, lock=True)
        previous = trail.image_url
        trail.image_url = url
        db.session.commit()
    except Exception:
        db.session.rollback()
        _discard_image(url)  # nothing refers to the new image
        raise
    if previous is not None:
        _discard_image(previous)
    social_services.invalidate_trail_caches()
    return url


def remove_trail_image(trail_id: int, author_id: int) -> None:
    """Remove the image of the trail; nothing happens when it has none."""
    trail = get_owned_trail(trail_id, author_id, lock=True)
    previous = trail.image_url
    if previous is None:
        db.session.rollback()  # releases the row lock
        return
    trail.image_url = None
    db.session.commit()
    _discard_image(previous)
    social_services.invalidate_trail_caches()


def _apply(trail: Trail, data: TrailInput) -> None:
    """Copy the validated input onto ``trail``.

    Raises:
        ValidationFailed: the massif does not exist.
    """
    if db.session.get(Massif, data.massif_id) is None:
        raise ValidationFailed(details={"massif_id": ["Unknown massif."]})
    trail.tags = _tags(data.tags)
    trail.massif_id = data.massif_id
    trail.name = data.name
    trail.trail_type = data.trail_type
    trail.length_km = data.length_km
    trail.ascent_m = data.ascent_m
    trail.peak_elevation_m = data.peak_elevation_m
    trail.peak_lat = data.peak_lat
    trail.peak_lon = data.peak_lon
    trail.season = data.season
    trail.start_time_of_day = data.start_time_of_day
    trail.duration_min = data.duration_min
    trail.difficulty = data.difficulty
    trail.group_size = data.group_size
    trail.equipment = data.equipment
    trail.sections = [
        TrailSection(position=position, description=description)
        for position, description in enumerate(data.section_descriptions, start=1)
    ]


def _tags(codes: tuple[TagCode, ...]) -> list[Tag]:
    if not codes:
        return []
    with db.session.no_autoflush:  # the trail is not complete yet
        tags = list(db.session.scalars(db.select(Tag).where(Tag.code.in_(codes))))
    if len(tags) != len(codes):
        raise RuntimeError("Tag rows are missing: run the database migrations.")
    return tags


def _discard_image(url: str) -> None:
    """Delete an image nothing refers to any more. A failure leaves an orphan and must not fail the request."""
    try:
        delete_image(url)
    except Exception:
        logger.exception("Could not delete an unused image")
