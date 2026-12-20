"""Email services (docs/contracts/module-interfaces.md, C1).

STUB (T-0.7): ``enqueue_comment_email`` validates the id and logs; no job is queued until T-2.3.
"""

import logging

logger = logging.getLogger(__name__)


def enqueue_comment_email(comment_id: int) -> None:
    """Queue the email to the trail author about a new comment (REQ-53); never fails the caller's saved comment."""
    if isinstance(comment_id, bool) or not isinstance(comment_id, int) or comment_id < 1:
        raise ValueError(f"comment_id must be a positive integer, got {comment_id!r}")
    logger.info("email stub: comment email for comment=%d", comment_id)
