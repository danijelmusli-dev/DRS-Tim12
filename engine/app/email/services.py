"""Email services (docs/contracts/module-interfaces.md, C1).

``enqueue_*`` put a job on the RQ queue and return at once, so an HTTP request never waits for SMTP (REQ-63). The jobs
are in ``jobs.py`` and are named by import path: this module is imported while the app is being built, and the jobs
import other modules' models.
"""

import logging
from typing import Final

from flask import current_app
from redis.exceptions import RedisError

from app.infra.queue import email_retry, get_queue

logger = logging.getLogger(__name__)

ROLE_DECISION_JOB: Final = "app.email.jobs.send_role_decision_email"
COMMENT_JOB: Final = "app.email.jobs.send_comment_email"


def _ensure_positive_id(name: str, value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer, got {value!r}")


def _enqueue(job: str, kind: str, entity_id: int) -> None:
    """Queue ``job`` with the email retry policy. A failure is logged and swallowed: the caller's data is saved."""
    if not current_app.config["MAIL_ENABLED"]:
        logger.info("email switched off (SMTP_HOST not set): %s email for %d not queued", kind, entity_id)
        return
    try:
        get_queue().enqueue(job, entity_id, retry=email_retry())
    except RedisError as error:
        logger.error(  # noqa: TRY400 (no traceback: it can name the Redis host)
            "could not queue the %s email for %d: %s", kind, entity_id, type(error).__name__
        )


def enqueue_comment_email(comment_id: int) -> None:
    """Queue the email to the trail author about a new comment (REQ-53); never fails the caller's saved comment.

    Raises:
        ValueError: ``comment_id`` is not a positive integer.
    """
    _ensure_positive_id("comment_id", comment_id)
    _enqueue(COMMENT_JOB, "comment", comment_id)


def enqueue_role_decision_email(request_id: int) -> None:
    """Queue the email telling the requester the admin's decision on an author request (REQ-18).

    Called after the decision is committed; the HTTP answer never waits for the email.

    Raises:
        ValueError: ``request_id`` is not a positive integer.
    """
    _ensure_positive_id("request_id", request_id)
    _enqueue(ROLE_DECISION_JOB, "role decision", request_id)
