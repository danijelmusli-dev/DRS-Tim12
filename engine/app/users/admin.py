"""Administration of accounts: list and delete (REQ-15, REQ-16; docs/contracts/api/users.md).

Kept apart from ``app.users.services`` because deleting needs ``app.realtime`` and ``app.social``, and
``app.users.services`` is imported by the auth module.
"""

import logging
from typing import Any, Final

from sqlalchemy import ColumnElement, Select, delete, or_

from app.auth.types import ADMIN_ROLE
from app.common.errors import Forbidden, NotFound
from app.common.pagination import PageMeta, PageParams, SortSpec, paginate
from app.extensions import db
from app.realtime.emit import disconnect_user
from app.social.services import invalidate_trail_caches
from app.users.models import User
from app.users.schemas import UserFilter

logger = logging.getLogger(__name__)

SORT_COLUMNS: Final[dict[str, Any]] = {"created_at": User.created_at, "last_name": User.last_name}
DEFAULT_SORT: Final = "-created_at"


def _search(term: str) -> ColumnElement[bool]:
    """Case-insensitive part of the first name, last name or email. ``autoescape`` makes ``%`` and ``_`` literal."""
    return or_(
        User.first_name.icontains(term, autoescape=True),
        User.last_name.icontains(term, autoescape=True),
        User.email.icontains(term, autoescape=True),
    )


def list_users(user_filter: UserFilter, sort: SortSpec, params: PageParams) -> tuple[list[User], PageMeta]:
    """One page of accounts (REQ-15). ``sort.field`` is a key of ``SORT_COLUMNS`` (checked by the route); the id breaks
    ties, so a page never repeats or skips a row."""
    statement: Select[tuple[User]] = db.select(User)
    if user_filter.role is not None:
        statement = statement.where(User.role == user_filter.role)
    if user_filter.search is not None:
        statement = statement.where(_search(user_filter.search))
    column = SORT_COLUMNS[sort.field]
    if sort.descending:
        statement = statement.order_by(column.desc(), User.id.desc())
    else:
        statement = statement.order_by(column.asc(), User.id.asc())
    return paginate(statement, params)


def delete_user(target_id: int, actor_id: int) -> None:
    """Delete an account and, through the database cascade, everything it owns (REQ-16, conventions.md §5).

    The admin rows are locked first (``FOR NO KEY UPDATE``, in id order), so two admins deleting each other at the same
    moment are serialised: the second one is no longer an admin when its turn comes and gets 403. Together with "not
    yourself" this keeps at least one admin, so the last admin can never be deleted. ``NO KEY UPDATE`` (not ``UPDATE``)
    leaves the foreign key checks of other writes that reference an admin (``reviewed_by``, an admin's comment...)
    unblocked, so they cannot deadlock with the cascade (lock order: ``app.users.role_requests``).

    After the commit the trail caches are cleared (the cascade bypasses C2's services, decision W5) and the deleted
    user's open sockets are closed. The deleted user's token stops working at once: every request loads the user.

    Raises:
        Forbidden: ``target_id`` is the caller, or the caller is no longer an admin.
        NotFound: the account does not exist.
    """
    if target_id == actor_id:
        raise Forbidden("You cannot delete your own account.")
    admin_ids = set(
        db.session.scalars(
            db.select(User.id).where(User.role == ADMIN_ROLE).order_by(User.id).with_for_update(key_share=True)
        )
    )
    if actor_id not in admin_ids:
        raise Forbidden
    exists = db.session.scalar(db.select(User.id).where(User.id == target_id).with_for_update())
    if exists is None:
        raise NotFound
    db.session.execute(delete(User).where(User.id == target_id))
    db.session.commit()
    logger.info("Account %d deleted by admin %d", target_id, actor_id)
    invalidate_trail_caches()
    disconnect_user(target_id)
