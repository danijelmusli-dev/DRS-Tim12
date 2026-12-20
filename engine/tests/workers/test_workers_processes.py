"""Worker processes (T-0.4): the RQ worker listens to every queue, the storm worker stops on request."""

import threading

import pytest
from flask import Flask

from app.infra.queue import QUEUE_NAMES
from app.infra.redis import get_binary_redis
from workers import storm_worker
from workers.rq_worker import build_worker


@pytest.mark.integration
def test_rq_worker_listens_to_every_queue_on_the_bytes_connection(integration_app: Flask) -> None:
    worker = build_worker(integration_app)  # rq.Worker talks to Redis when it is created

    assert {queue.name for queue in worker.queues} == set(QUEUE_NAMES)
    assert worker.connection is get_binary_redis()


def test_storm_worker_runs_a_cycle_and_stops_when_asked(app: Flask, monkeypatch: pytest.MonkeyPatch) -> None:
    stop = threading.Event()
    cycles: list[Flask] = []

    def one_cycle_then_stop(cycle_app: Flask) -> None:
        cycles.append(cycle_app)
        stop.set()

    monkeypatch.setattr(storm_worker, "run_cycle", one_cycle_then_stop)

    storm_worker.run_forever(app, stop)

    assert cycles == [app]


def test_storm_worker_stub_cycle_logs(app: Flask, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level("INFO", logger="workers.storm_worker"):
        storm_worker.run_cycle(app)

    assert "storm worker stub" in caplog.text
