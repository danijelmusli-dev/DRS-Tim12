"""Email services (docs/contracts/module-interfaces.md, C1).

STUB (T-0.7, T-2.2): ``enqueue_comment_email`` and ``enqueue_role_decision_email`` validate the id and log; no job is
queued until T-2.3.
"""

import logging

logger = logging.getLogger(__name__)


def _ensure_positive_id(name: str, value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer, got {value!r}")


def enqueue_comment_email(comment_id: int) -> None:
    """Queue the email to the trail author about a new comment (REQ-53); never fails the caller's saved comment."""
    _ensure_positive_id("comment_id", comment_id)
    logger.info("email stub: comment email for comment=%d", comment_id)


def enqueue_role_decision_email(request_id: int) -> None:
    """Queue the email telling the requester the admin's decision on an author request (REQ-18).

    Called after the decision is committed; the HTTP answer never waits for the email.

    Raises:
        ValueError: ``request_id`` is not a positive integer.
    """
    _ensure_positive_id("request_id", request_id)
    logger.info("email stub: role decision email for request=%d", request_id)
