"""Traversal logs and the trail record (docs/contracts/api/activity.md; REQ-28 – REQ-31). Owner: C3 Nikola.

Rules that shape this module:

* The trail record is never stored: it is the fastest log of the trail, read with a query (REQ-31).
* Only the owner of a log changes or deletes it, an admin included (REQ-29).
* ``upload_image`` stores the image at once and in its own transaction. So the input is validated and the trail is
  checked first, the image is stored while no row is locked, and an image nothing refers to is deleted again.
* An old image is deleted only after the row that showed it was committed. A failed deletion is logged, never raised.

After the commit of a new log the followers of the trail are notified (REQ-34); see ``_notify_followers``.
Following and ``get_followed_trails`` live in ``app.activity.follows``; ``get_followed_trails`` is re-exported here
because C4 imports it from this module.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from werkzeug.datastructures import FileStorage

from app.activity.follows import get_followed_trails as get_followed_trails  # re-exported for C4
from app.activity.models import TrailLog
from app.activity.notices import trail_log_event_key, trail_log_message, trail_log_payload
from app.activity.references import (
    ensure_trail_exists,
    is_foreign_key_violation,
    vanished_parent,
)
from app.activity.schemas import MAX_DATABASE_ID, trail_log_created_payload
from app.activity.types import LogEntry, WeatherCondition
from app.common.errors import Forbidden, NotFound, Unauthorized, ValidationFailed
from app.common.pagination import PageMeta, PageParams, paginate
from app.extensions import db
from app.notifications.services import notify_followers
from app.notifications.types import NotificationType
from app.realtime.emit import emit_to_trail
from app.realtime.events import ServerEvent
from app.trails.models import Trail
from app.uploads.services import delete_image, upload_image
from app.uploads.storage import OwnerNotFoundError
from app.users.models import User

logger = logging.getLogger(__name__)

LOG_NOT_FOUND = "Log not found."
EMPTY_UPDATE_MESSAGE = "Send at least one field to change."
_RECORD_ORDER = (TrailLog.duration_min, TrailLog.traversed_on, TrailLog.id)  # fastest, then earliest, then first
_PLAIN_FIELDS = ("traversed_on", "duration_min", "distance_km")


@dataclass(frozen=True, slots=True)
class CreatedLog:
    entry: LogEntry
    is_new_record: bool


# --- Reading ---------------------------------------------------------------------------------------------------------


def _entries(logs: Sequence[TrailLog]) -> list[LogEntry]:
    """Logs with the trail and user names, with two queries however many logs there are.

    A log whose trail or user vanished between the queries was deleted meanwhile and is left out.
    """
    if not logs:
        return []
    trail_ids = {log.trail_id for log in logs}
    user_ids = {log.user_id for log in logs}
    trail_rows = db.session.execute(db.select(Trail.id, Trail.name).where(Trail.id.in_(trail_ids)))
    trail_names = {trail.id: trail.name for trail in trail_rows}
    user_rows = db.session.execute(db.select(User.id, User.first_name, User.last_name).where(User.id.in_(user_ids)))
    users = {user.id: (user.first_name, user.last_name) for user in user_rows}
    return [
        LogEntry(
            id=log.id,
            trail_id=log.trail_id,
            trail_name=trail_names[log.trail_id],
            user_id=log.user_id,
            user_first_name=users[log.user_id][0],
            user_last_name=users[log.user_id][1],
            traversed_on=log.traversed_on,
            duration_min=log.duration_min,
            distance_km=log.distance_km,
            weather_condition=WeatherCondition(log.weather_condition),
            image_url=log.image_url,
            created_at=log.created_at,
            updated_at=log.updated_at,
        )
        for log in logs
        if log.trail_id in trail_names and log.user_id in users
    ]


def _newest_first() -> tuple[Any, Any]:
    return TrailLog.traversed_on.desc(), TrailLog.id.desc()


def list_trail_logs(trail_id: int, params: PageParams) -> tuple[list[LogEntry], PageMeta]:
    """One page of a trail's logs, newest first (REQ-30).

    Raises:
        NotFound: there is no such trail.
    """
    ensure_trail_exists(trail_id)
    statement = db.select(TrailLog).where(TrailLog.trail_id == trail_id).order_by(*_newest_first())
    logs, meta = paginate(statement, params)
    return _entries(logs), meta


def list_user_logs(user_id: int, params: PageParams, trail_id: int | None = None) -> tuple[list[LogEntry], PageMeta]:
    """One page of the user's own logs, newest first, optionally only those of one trail (REQ-29)."""
    statement = db.select(TrailLog).where(TrailLog.user_id == user_id)
    if trail_id is not None:
        statement = statement.where(TrailLog.trail_id == trail_id)
    logs, meta = paginate(statement.order_by(*_newest_first()), params)
    return _entries(logs), meta


def get_log(log_id: int) -> LogEntry:
    """Raises:
    NotFound: there is no such log.
    """
    log = None if log_id > MAX_DATABASE_ID else db.session.get(TrailLog, log_id)
    entries = _entries([log]) if log is not None else []
    if not entries:
        raise NotFound(LOG_NOT_FOUND)
    return entries[0]


def get_trail_record(trail_id: int) -> LogEntry | None:
    """The fastest traversal of the trail by anyone, or ``None`` when it has no logs (REQ-31).

    Ties: the earlier ``traversed_on`` wins, then the smaller ``id``.

    Raises:
        NotFound: there is no such trail.
    """
    ensure_trail_exists(trail_id)
    log = db.session.scalars(
        db.select(TrailLog).where(TrailLog.trail_id == trail_id).order_by(*_RECORD_ORDER).limit(1)
    ).first()
    entries = _entries([log]) if log is not None else []
    return entries[0] if entries else None


def _record_id(trail_id: int) -> int | None:
    record_id: int | None = db.session.scalar(
        db.select(TrailLog.id).where(TrailLog.trail_id == trail_id).order_by(*_RECORD_ORDER).limit(1)
    )
    return record_id


def get_trail_log_image_urls(trail_id: int) -> list[str]:
    """Image URLs of the trail's logs, for the caller that is about to delete the trail (module-interfaces.md, C3).

    Read before the delete: the database cascade removes the log rows without passing through any service.

    Returns:
        The URLs, empty when no log of the trail has an image (or the trail does not exist).

    Raises:
        sqlalchemy.exc.OperationalError: database unavailable.

    Idempotency: read-only.
    """
    urls = db.session.scalars(
        db.select(TrailLog.image_url).where(TrailLog.trail_id == trail_id, TrailLog.image_url.is_not(None))
    )
    return [url for url in urls if url is not None]


def get_owned_log(log_id: int, user_id: int, *, lock: bool = False) -> TrailLog:
    """The log, if ``user_id`` wrote it. ``lock`` holds the row until the transaction ends.

    Raises:
        NotFound: there is no such log.
        Forbidden: somebody else wrote it (an admin may not change it either).
    """
    log: TrailLog | None = None
    if log_id <= MAX_DATABASE_ID:
        if lock:
            log = db.session.get(TrailLog, log_id, with_for_update=True, populate_existing=True)
        else:
            log = db.session.get(TrailLog, log_id)
    if log is None:
        raise NotFound(LOG_NOT_FOUND)
    if log.user_id != user_id:
        raise Forbidden
    return log


# --- Writing ---------------------------------------------------------------------------------------------------------


def create_log(user_id: int, trail_id: int, data: dict[str, Any]) -> CreatedLog:
    """Save a traversal of ``trail_id`` by ``user_id`` and tell the viewers of the trail.

    Args:
        data: validated ``LogCreateSchema`` output (``image`` is an uploaded file, optional).

    Raises:
        NotFound: the trail does not exist (also when it is deleted while the request runs).
        Unauthorized: the account was deleted while the request runs.
        ValidationFailed, PayloadTooLarge, UnsupportedMediaType: the image is not acceptable.
    """
    ensure_trail_exists(trail_id)  # before any byte of the image is stored
    file: FileStorage | None = data.get("image")
    image_url = _store_image(file, user_id)
    try:
        log = TrailLog(user_id=user_id, trail_id=trail_id, image_url=image_url, **_plain_values(data))
        db.session.add(log)
        db.session.flush()
        db.session.refresh(log)
        entry = _entries([log])[0]
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        _discard_image(image_url)
        if not is_foreign_key_violation(error):
            raise  # a check or unique violation is a bug, not a deleted trail or account
        raise vanished_parent(trail_id) from None
    except Exception:
        db.session.rollback()
        _discard_image(image_url)
        raise
    is_new_record = _announce(entry)
    _notify_followers(entry)  # separate from the event: neither may stop the other
    return CreatedLog(entry, is_new_record)


def update_log(log_id: int, user_id: int, data: dict[str, Any]) -> LogEntry:
    """Change some fields of the user's own log, replace or remove its image (REQ-29).

    Args:
        data: validated ``LogUpdateSchema`` output.

    Raises:
        ValidationFailed: nothing to change.
        NotFound, Forbidden: no such log, or it is somebody else's (checked again under the row lock).
        PayloadTooLarge, UnsupportedMediaType: the image is not acceptable.
    """
    file: FileStorage | None = data.get("image")
    remove_image = bool(data.get("remove_image"))
    if not (file or remove_image or any(field in data for field in (*_PLAIN_FIELDS, "weather_condition"))):
        raise ValidationFailed(details={"_schema": [EMPTY_UPDATE_MESSAGE]})
    new_url = _store_image(file, user_id)  # while no row is locked
    try:
        # Read again with the lock: a parallel request may have replaced the image or deleted the log meanwhile.
        log = get_owned_log(log_id, user_id, lock=True)
        previous = log.image_url
        for field, value in _plain_values(data).items():
            setattr(log, field, value)
        if new_url is not None:
            log.image_url = new_url
        elif remove_image:
            log.image_url = None
        log.updated_at = func.now()
        db.session.flush()
        db.session.refresh(log)
        entry = _entries([log])[0]
        db.session.commit()
    except Exception:
        db.session.rollback()
        _discard_image(new_url)
        raise
    if previous is not None and previous != entry.image_url:
        _discard_image(previous)
    return entry


def delete_log(log_id: int, user_id: int) -> None:
    """Delete the user's own log and its image. Notifications about it stay, with ``log_id`` set to NULL (REQ-29).

    Raises:
        NotFound, Forbidden: no such log, or it is somebody else's.
    """
    try:
        log = get_owned_log(log_id, user_id, lock=True)
        previous = log.image_url
        db.session.delete(log)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    _discard_image(previous)


# --- Helpers ---------------------------------------------------------------------------------------------------------


def _plain_values(data: dict[str, Any]) -> dict[str, Any]:
    """The column values of the validated input (``image`` and ``remove_image`` are handled apart)."""
    values = {field: data[field] for field in _PLAIN_FIELDS if field in data}
    if "weather_condition" in data:
        values["weather_condition"] = WeatherCondition(data["weather_condition"]).value
    return values


def _store_image(file: FileStorage | None, user_id: int) -> str | None:
    if file is None:
        return None
    try:
        return upload_image(file, owner_id=user_id)
    except OwnerNotFoundError:
        raise Unauthorized from None  # the account was deleted while the request ran


def _announce(entry: LogEntry) -> bool:
    """After the commit: find out whether the new log is the trail record and tell the trail's viewers.

    The log is saved, so nothing here may fail the request (the client would send it again).
    """
    is_new_record = False
    try:
        is_new_record = _record_id(entry.trail_id) == entry.id
    except Exception as error:
        db.session.rollback()
        logger.error("Could not tell whether log %s is a trail record: %s", entry.id, type(error).__name__)  # noqa: TRY400
    try:
        payload = trail_log_created_payload(entry, is_new_record=is_new_record)
        emit_to_trail(entry.trail_id, ServerEvent.TRAIL_LOG_CREATED.value, dict(payload))
    except Exception as error:
        logger.error("Could not send trail.log.created for log %s: %s", entry.id, type(error).__name__)  # noqa: TRY400
    return is_new_record


def _notify_followers(entry: LogEntry) -> None:
    """After the commit: one stored notification and one ``notification.created`` per follower (REQ-34).

    The one who logged the traversal is left out, also when they follow the trail. ``notify_followers`` commits itself,
    so it runs only now that the log is saved. Its failure (database, Redis, a log deleted meanwhile) is logged without
    personal data and never fails the request.
    """
    try:
        notify_followers(
            entry.trail_id,
            NotificationType.TRAIL_LOG,
            trail_log_message(entry),
            trail_log_event_key(entry.id),
            payload=dict(trail_log_payload(entry)),
            log_id=entry.id,
            exclude_user_id=entry.user_id,
        )
    except Exception as error:
        db.session.rollback()
        logger.error("Could not notify the followers of log %s: %s", entry.id, type(error).__name__)  # noqa: TRY400


def _discard_image(url: str | None) -> None:
    """Delete an image nothing refers to any more. A failure leaves an orphan and must not fail the request."""
    if url is None:
        return
    try:
        delete_image(url)
    except Exception:
        logger.exception("Could not delete an unused image")
