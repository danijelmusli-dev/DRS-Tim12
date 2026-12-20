"""Storm worker process (REQ-45 – REQ-51). Run: ``python -m workers.storm_worker``.

STUB (T-0.4): keeps the ``storm-worker`` container running and logs one line per cycle. The real cycle
(``module-interfaces.md``, section C4, "Storm worker") replaces ``run_cycle`` in T-3.7.
"""

import logging
import signal
import threading
from types import FrameType

from flask import Flask

from app.factory import create_app, get_settings

# A fixed name: under `python -m` this module is `__main__`, which would not follow LOG_LEVEL.
logger = logging.getLogger("workers.storm_worker")

SECONDS_PER_MINUTE = 60


def run_cycle(app: Flask) -> None:
    """One storm check. STUB: logs only."""
    with app.app_context():
        logger.info("storm worker stub: cycle skipped (storm check comes in T-3.7)")


def run_forever(app: Flask, stop: threading.Event) -> None:
    """Run a cycle every ``STORM_INTERVAL_MIN`` minutes until ``stop`` is set (SIGTERM from ``docker stop``)."""
    interval_s = get_settings(app).storm_interval_min * SECONDS_PER_MINUTE
    while not stop.is_set():
        run_cycle(app)
        stop.wait(interval_s)
    logger.info("storm worker stopped")


def main() -> None:
    app = create_app()
    stop = threading.Event()

    def request_stop(_signum: int, _frame: FrameType | None) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    logger.info("storm worker started, interval %s min", get_settings(app).storm_interval_min)
    run_forever(app, stop)


if __name__ == "__main__":
    main()
