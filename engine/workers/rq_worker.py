"""RQ worker process: runs queued jobs (emails, PDF reports) inside the Flask app context.

Run: ``python -m workers.rq_worker``. Docker Compose starts it as the ``worker`` service. Not monkey-patched by gevent
(websocket-events.md §2); jobs that emit Socket.IO events go through the Redis message queue.
"""

import logging

from flask import Flask
from rq import Worker

from app.factory import create_app
from app.infra.queue import QUEUE_NAMES, get_queue

# A fixed name: under `python -m` this module is `__main__`, which would not follow LOG_LEVEL.
logger = logging.getLogger("workers.rq_worker")


def build_worker(app: Flask) -> Worker:
    """A worker listening to every queue in ``QUEUE_NAMES``, on the same bytes connection as ``get_queue``."""
    with app.app_context():
        queues = [get_queue(name) for name in sorted(QUEUE_NAMES)]
    return Worker(queues, connection=queues[0].connection)


def main() -> None:
    app = create_app()
    worker = build_worker(app)
    logger.info("RQ worker listening to: %s", ", ".join(queue.name for queue in worker.queues))
    with app.app_context():
        # The scheduler is needed for jobs enqueued with Retry(interval=...) (email retries, conventions §6).
        worker.work(with_scheduler=True)


if __name__ == "__main__":
    main()
