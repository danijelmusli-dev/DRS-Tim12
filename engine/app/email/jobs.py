"""RQ jobs that send email (REQ-18, REQ-53, REQ-63). ``services.py`` queues them by import path.

A job gets an id, never an object (conventions §6): it loads what it needs, closes the database session, and only then
talks to the SMTP server. A row that is gone is not an error (nothing to send, and a retry would not help). A delivery
failure is raised, so RQ retries it (10, 30, 60 s); a permanent refusal is logged and dropped. Logs carry ids only,
never addresses or text.

Each job sends at most once per id: a short-lived Redis key (``redis-keys.md``) marks a delivered mail, so a retry or a
job queued twice sends nothing the second time.
"""

import logging
from typing import Final

from flask import current_app
from redis.exceptions import RedisError
from sqlalchemy.orm import aliased

from app.config import MailSettings
from app.email.messages import EmailContent, build_message, comment_content, full_name, role_decision_content
from app.email.sender import MailRejectedError, build_sender
from app.extensions import db
from app.factory import get_settings
from app.infra.redis import get_redis
from app.social.models import Comment
from app.trails.models import Trail
from app.users.models import APPROVED, PENDING, RoleRequest, User

logger = logging.getLogger(__name__)

SENT_KEY_TTL_S: Final = 24 * 60 * 60  # far longer than the retry window (about 100 s)
ROLE_DECISION_SENT_KEY: Final = "email:sent:role-decision:{}"
COMMENT_SENT_KEY: Final = "email:sent:comment:{}"


def _mail_settings() -> MailSettings | None:
    return get_settings(current_app).mail


def _deliver(sent_key: str, recipient: str, content: EmailContent) -> None:
    """Send once. Raises ``MailDeliveryError`` for a failure worth retrying."""
    mail = _mail_settings()
    if mail is None:
        logger.info("email switched off (SMTP_HOST not set): %s not sent", sent_key)
        return
    try:
        build_sender(mail).send(build_message(mail, recipient, content))
    except MailRejectedError as error:
        logger.error("email %s refused for good, not retrying: %s", sent_key, error)  # noqa: TRY400
        return
    _mark_sent(sent_key)


def _mark_sent(sent_key: str) -> None:
    """The mail is out. If Redis cannot record that, raising would make RQ send it a second time."""
    try:
        get_redis().set(sent_key, "1", ex=SENT_KEY_TTL_S)
    except RedisError as error:
        logger.error(  # noqa: TRY400 (no traceback: it can name the Redis host)
            "email %s was sent but not marked as sent: %s", sent_key, type(error).__name__
        )


def _already_sent(sent_key: str) -> bool:
    if get_redis().exists(sent_key):
        logger.info("email %s was already sent", sent_key)
        return True
    return False


def send_role_decision_email(request_id: int) -> None:
    """Tell the requester the admin's decision (REQ-18)."""
    sent_key = ROLE_DECISION_SENT_KEY.format(request_id)
    if _already_sent(sent_key):
        return
    try:
        row = db.session.execute(
            db.select(RoleRequest.status, RoleRequest.rejection_reason, User.first_name, User.email)
            .join(User, User.id == RoleRequest.user_id)
            .where(RoleRequest.id == request_id)
        ).one_or_none()
    finally:
        db.session.remove()  # no database connection is held while the SMTP server answers
    if row is None:
        logger.warning("role decision email: request %d does not exist (any more)", request_id)
        return
    if row.status == PENDING:
        logger.warning("role decision email: request %d is not decided yet", request_id)
        return
    content = role_decision_content(
        first_name=row.first_name, approved=row.status == APPROVED, reason=row.rejection_reason
    )
    _deliver(sent_key, row.email, content)


def send_comment_email(comment_id: int) -> None:
    """Tell a trail's author who commented on it and what they wrote (REQ-53). Nothing for the author's own comment."""
    sent_key = COMMENT_SENT_KEY.format(comment_id)
    if _already_sent(sent_key):
        return
    author, commenter = aliased(User), aliased(User)
    row = db.session.execute(
        db.select(
            Comment.user_id,
            Comment.title,
            Comment.text,
            Trail.name.label("trail_name"),
            Trail.author_id,
            author.first_name.label("author_first_name"),
            author.email.label("author_email"),
            commenter.first_name.label("commenter_first_name"),
            commenter.last_name.label("commenter_last_name"),
        )
        .select_from(Comment)
        .join(Trail, Trail.id == Comment.trail_id)
        .join(author, author.id == Trail.author_id)
        .join(commenter, commenter.id == Comment.user_id)
        .where(Comment.id == comment_id)
    ).one_or_none()
    db.session.remove()
    if row is None:
        logger.warning("comment email: comment %d does not exist (any more)", comment_id)
        return
    if row.user_id == row.author_id:  # decision K1: commenting on your own trail sends no email
        return
    content = comment_content(
        author_first_name=row.author_first_name,
        commenter_name=full_name(row.commenter_first_name, row.commenter_last_name),
        trail_name=row.trail_name,
        comment_title=row.title,
        comment_text=row.text,
    )
    _deliver(sent_key, row.author_email, content)
