"""Author role requests: ask, decide, list (REQ-14, REQ-17, REQ-19; docs/contracts/api/users.md).

Kept apart from ``app.users.services`` because it needs ``app.realtime`` and ``app.email``, and ``app.users.services``
is imported by the auth module (the same reason ``app.users.profile`` is separate).

Lock order, the same in every function that touches both: the requester's ``users`` row first, then the
``role_requests`` row. Deleting an account (``app.users.admin``) takes the same order, so the two cannot deadlock.
"""

import logging
from datetime import UTC, datetime
from typing import Final

from sqlalchemy import Select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from app.common.errors import Conflict, Forbidden, NotFound, Unauthorized
from app.common.pagination import PageMeta, PageParams, paginate
from app.email.services import enqueue_role_decision_email
from app.extensions import db
from app.realtime.emit import emit_to_admins, emit_to_user
from app.realtime.events import RoleRequestCreatedPayload, RoleRequestReviewedPayload, ServerEvent
from app.users.models import RoleRequest, User
from app.users.schemas import ALL_STATUSES, format_timestamp
from app.users.services import violated_constraint

logger = logging.getLogger(__name__)

PENDING: Final = "pending"
APPROVED: Final = "approved"
REJECTED: Final = "rejected"
REQUESTER_ROLE: Final = "hiker"
AUTHOR_ROLE: Final = "author"
ONE_PENDING_INDEX: Final = "uq_role_requests_user_pending"


def _lock_user(user_id: int) -> User | None:
    user: User | None = db.session.scalar(db.select(User).where(User.id == user_id).with_for_update())
    return user


def create_author_request(user_id: int) -> RoleRequest:
    """Store a pending author request of a hiker and tell the admins (REQ-14, REQ-19).

    Raises:
        Unauthorized: the user no longer exists.
        Forbidden: the user is no longer a hiker (e.g. approved by another request meanwhile).
        Conflict: the user already has a pending request (the partial unique index decides, also under a race).
    """
    user = _lock_user(user_id)
    if user is None:
        raise Unauthorized
    if user.role != REQUESTER_ROLE:
        raise Forbidden("Only a hiker can ask for the author role.")
    request = RoleRequest(user_id=user_id)
    db.session.add(request)
    try:
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        if violated_constraint(error) != ONE_PENDING_INDEX:
            raise
        raise Conflict("An author request is already pending.") from None
    emit_to_admins(ServerEvent.ROLE_REQUEST_CREATED, dict(_created_payload(request, user)))
    return request


def get_latest_request(user_id: int) -> RoleRequest | None:
    """The user's newest author request, or ``None`` when there is none."""
    request: RoleRequest | None = db.session.scalar(
        db.select(RoleRequest)
        .where(RoleRequest.user_id == user_id)
        .order_by(RoleRequest.created_at.desc(), RoleRequest.id.desc())
        .limit(1)
    )
    return request


def list_requests(status: str, params: PageParams) -> tuple[list[RoleRequest], PageMeta]:
    """One page of author requests with their requester loaded (REQ-17, REQ-19).

    ``status`` is ``pending``, ``approved``, ``rejected`` or ``all`` (validated by the route). Pending requests come
    oldest first (the queue an admin works through), the others newest first.
    """
    statement: Select[tuple[RoleRequest]] = db.select(RoleRequest).options(joinedload(RoleRequest.user))
    if status != ALL_STATUSES:
        statement = statement.where(RoleRequest.status == status)
    if status == PENDING:
        statement = statement.order_by(RoleRequest.created_at.asc(), RoleRequest.id.asc())
    else:
        statement = statement.order_by(RoleRequest.created_at.desc(), RoleRequest.id.desc())
    return paginate(statement, params)


def approve_request(request_id: int, admin_id: int) -> RoleRequest:
    """Approve a pending request: the requester becomes an author at once, no new login needed (REQ-17).

    Returns the decided request with its requester loaded (admin view).

    Raises:
        NotFound: the request does not exist (or its requester was deleted with it).
        Conflict: the request was already decided.
    """
    return _decide(request_id, admin_id, APPROVED, None)


def reject_request(request_id: int, admin_id: int, reason: str) -> RoleRequest:
    """Reject a pending request with the (validated) reason (REQ-17). Raises like ``approve_request``."""
    return _decide(request_id, admin_id, REJECTED, reason)


def _decide(request_id: int, admin_id: int, status: str, reason: str | None) -> RoleRequest:
    requester_id = db.session.scalar(db.select(RoleRequest.user_id).where(RoleRequest.id == request_id))
    if requester_id is None or _lock_user(requester_id) is None:
        raise NotFound
    request: RoleRequest | None = db.session.scalar(
        db.select(RoleRequest).where(RoleRequest.id == request_id).with_for_update()
    )
    if request is None:
        raise NotFound
    if request.status != PENDING:
        raise Conflict("This request has already been decided.")
    request.status = status
    request.rejection_reason = reason
    request.reviewed_by = admin_id
    request.reviewed_at = datetime.now(UTC)
    if status == APPROVED:
        # Only a hiker is promoted: an account that became admin meanwhile is never downgraded.
        db.session.execute(
            update(User).where(User.id == requester_id, User.role == REQUESTER_ROLE).values(role=AUTHOR_ROLE)
        )
    db.session.commit()
    decided = _with_requester(request_id)
    _announce_decision(decided)
    return decided


def _with_requester(request_id: int) -> RoleRequest:
    """The request with its requester loaded, for the admin view. Called right after the commit, under no lock: the
    row can only be gone if the requester was deleted in between."""
    request: RoleRequest | None = db.session.scalar(
        db.select(RoleRequest).options(joinedload(RoleRequest.user)).where(RoleRequest.id == request_id)
    )
    if request is None:
        raise NotFound
    return request


def _announce_decision(request: RoleRequest) -> None:
    """After the commit: the requester's open pages and every admin list refresh (REQ-19); the email is queued
    (REQ-18). None of these can undo the decision."""
    payload = dict(_reviewed_payload(request))
    emit_to_user(request.user_id, ServerEvent.ROLE_REQUEST_REVIEWED, payload)
    emit_to_admins(ServerEvent.ROLE_REQUEST_REVIEWED, payload)
    try:
        enqueue_role_decision_email(request.id)
    except Exception:  # the decision stands; the requester still sees it in the app
        logger.error("Could not queue the role decision email for request=%d", request.id, exc_info=True)


def _created_payload(request: RoleRequest, user: User) -> RoleRequestCreatedPayload:
    return {
        "request_id": request.id,
        "user": {"id": user.id, "first_name": user.first_name, "last_name": user.last_name, "email": user.email},
        "status": "pending",
        "created_at": format_timestamp(request.created_at),
    }


def _reviewed_payload(request: RoleRequest) -> RoleRequestReviewedPayload:
    if request.reviewed_by is None or request.reviewed_at is None:  # set in the same commit; a bug otherwise
        raise RuntimeError("A decided request has no reviewer or review time")
    return {
        "request_id": request.id,
        "user_id": request.user_id,
        "status": "approved" if request.status == APPROVED else "rejected",
        "rejection_reason": request.rejection_reason,
        "reviewed_by": request.reviewed_by,
        "reviewed_at": format_timestamp(request.reviewed_at),
    }
