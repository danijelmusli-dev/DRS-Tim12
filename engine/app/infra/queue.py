"""RQ queue access (docs/contracts/module-interfaces.md, C4 ``get_queue``; conventions.md §6).

The worker container listens to the queues in ``QUEUE_NAMES``. Owners of a job set its timeout and retry per call,
using the defaults below.
"""

from typing import Final

from rq import Queue, Retry

from app.infra.redis import get_binary_redis

DEFAULT_QUEUE: Final = "default"
QUEUE_NAMES: Final = frozenset({DEFAULT_QUEUE})

DEFAULT_JOB_TIMEOUT_S: Final = 60
PDF_JOB_TIMEOUT_S: Final = 180
EMAIL_RETRY_MAX: Final = 3
EMAIL_RETRY_INTERVALS_S: Final = (10, 30, 60)


def get_queue(name: str = DEFAULT_QUEUE) -> Queue:
    """Return the RQ queue ``name`` bound to ``REDIS_URL``.

    RQ stores pickled bytes, so the queue uses its own connection with ``decode_responses=False``; never pass
    ``get_redis()`` to RQ. Jobs get ``DEFAULT_JOB_TIMEOUT_S`` unless the caller passes ``job_timeout``
    (``PDF_JOB_TIMEOUT_S`` for the PDF report).

    Raises:
        ValueError: unknown queue name.
        redis.exceptions.ConnectionError: raised by ``enqueue`` when Redis is down (the API maps it to 503).
    """
    if name not in QUEUE_NAMES:
        raise ValueError(f"Unknown queue {name!r}; known queues: {', '.join(sorted(QUEUE_NAMES))}")
    return Queue(name, connection=get_binary_redis(), default_timeout=DEFAULT_JOB_TIMEOUT_S)


def email_retry() -> Retry:
    """Retry policy for email jobs: 3 retries after 10, 30 and 60 seconds (conventions §6)."""
    return Retry(max=EMAIL_RETRY_MAX, interval=list(EMAIL_RETRY_INTERVALS_S))
