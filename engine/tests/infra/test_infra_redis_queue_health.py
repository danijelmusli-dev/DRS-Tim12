"""``get_redis``, ``get_queue`` (module-interfaces.md, C4) and ``GET /api/health`` (T-0.3 acceptance)."""

import pytest
from flask import Flask
from flask.testing import FlaskClient
from rq import Retry

from app.infra import redis as infra_redis
from app.infra.queue import (
    DEFAULT_JOB_TIMEOUT_S,
    EMAIL_RETRY_INTERVALS_S,
    EMAIL_RETRY_MAX,
    email_retry,
    get_queue,
)
from app.infra.redis import get_binary_redis, get_redis, init_redis


def test_get_redis_before_init_is_a_programming_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(infra_redis, "_url", None)
    monkeypatch.setattr(infra_redis, "_text_client", None)

    with pytest.raises(RuntimeError, match="create the app"):
        get_redis()


@pytest.mark.usefixtures("app")
def test_get_redis_returns_one_shared_text_client() -> None:
    first = get_redis()

    assert first is get_redis()
    assert first.get_connection_kwargs()["decode_responses"] is True


@pytest.mark.usefixtures("app")
def test_queue_uses_a_separate_bytes_connection() -> None:
    queue = get_queue()

    assert queue.name == "default"
    assert queue.connection is get_binary_redis()
    assert queue.connection is not get_redis()
    assert queue.connection.get_connection_kwargs()["decode_responses"] is False
    assert queue._default_timeout == DEFAULT_JOB_TIMEOUT_S


def test_new_url_replaces_the_clients(app: Flask) -> None:
    old = get_redis()

    init_redis("redis://127.0.0.1:1/2")

    assert get_redis() is not old
    assert get_redis().get_connection_kwargs()["db"] == 2


@pytest.mark.usefixtures("app")
def test_unknown_queue_is_rejected() -> None:
    with pytest.raises(ValueError, match="Unknown queue 'emails'"):
        get_queue("emails")


def test_email_retry_policy_matches_conventions() -> None:
    retry = email_retry()

    assert isinstance(retry, Retry)
    assert retry.max == EMAIL_RETRY_MAX == 3
    assert tuple(retry.intervals) == EMAIL_RETRY_INTERVALS_S == (10, 30, 60)


def test_health_is_503_when_database_and_redis_are_down(client: FlaskClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 503
    assert response.get_json() == {
        "error": {"code": "SERVICE_UNAVAILABLE", "message": "The service is temporarily unavailable. Try again later."}
    }


@pytest.mark.integration
def test_health_is_ok_with_real_database_and_redis(integration_client: FlaskClient) -> None:
    response = integration_client.get("/api/health")

    assert response.status_code == 200
    assert response.get_json() == {"data": {"db": "ok", "redis": "ok"}}


@pytest.mark.integration
@pytest.mark.usefixtures("integration_app")
def test_redis_values_are_strings() -> None:
    get_redis().set("test:key", "vrednost č", ex=10)

    assert get_redis().get("test:key") == "vrednost č"


@pytest.mark.integration
@pytest.mark.usefixtures("integration_app")
def test_jobs_can_be_enqueued() -> None:
    queue = get_queue()

    job = queue.enqueue("math.sqrt", 16, job_timeout=5)

    assert job.get_status() == "queued"
    assert queue.count == 1
    assert job.timeout == 5
