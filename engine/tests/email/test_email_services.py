"""enqueue_comment_email and enqueue_role_decision_email: queue a job by import path, never fail the caller."""

import logging
from collections.abc import Callable
from dataclasses import replace
from unittest.mock import MagicMock

import pytest
from flask import Flask
from redis.exceptions import ConnectionError as RedisConnectionError
from rq.utils import import_attribute

from app.email import services
from app.email.services import enqueue_comment_email, enqueue_role_decision_email
from app.factory import SETTINGS_KEY, get_settings
from tests.email.conftest import MAIL

Enqueue = Callable[[int], None]


@pytest.fixture
def mail_on(app: Flask) -> Flask:
    """The plain unit app with SMTP switched on; the queue is faked by each test."""
    app.config[SETTINGS_KEY] = replace(get_settings(app), mail=MAIL)
    app.config["MAIL_ENABLED"] = True
    return app


@pytest.fixture
def queue(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    fake = MagicMock()
    monkeypatch.setattr(services, "get_queue", lambda: fake)
    return fake


# ----- argument checks (work with or without an app context) -----


@pytest.mark.parametrize("enqueue", [enqueue_comment_email, enqueue_role_decision_email])
@pytest.mark.parametrize("bad", [0, -1, True, "5", None, 1.0])
def test_rejects_invalid_ids(enqueue: Enqueue, bad: object) -> None:
    with pytest.raises(ValueError, match="must be a positive integer"):
        enqueue(bad)  # type: ignore[arg-type]


def test_the_error_names_the_argument() -> None:
    with pytest.raises(ValueError, match="comment_id"):
        enqueue_comment_email(0)
    with pytest.raises(ValueError, match="request_id"):
        enqueue_role_decision_email(0)


# ----- mail switched off -----


@pytest.mark.parametrize("enqueue", [enqueue_comment_email, enqueue_role_decision_email])
def test_nothing_is_queued_while_email_is_off(
    app: Flask, queue: MagicMock, enqueue: Enqueue, caplog: pytest.LogCaptureFixture
) -> None:
    with app.app_context(), caplog.at_level(logging.INFO):
        enqueue(9)

    queue.enqueue.assert_not_called()
    assert "email switched off" in caplog.text


# ----- mail switched on -----


@pytest.mark.parametrize(
    ("enqueue", "job"),
    [
        (enqueue_comment_email, "app.email.jobs.send_comment_email"),
        (enqueue_role_decision_email, "app.email.jobs.send_role_decision_email"),
    ],
)
def test_the_job_is_queued_by_import_path_with_the_id_and_the_email_retry(
    mail_on: Flask, queue: MagicMock, enqueue: Enqueue, job: str
) -> None:
    with mail_on.app_context():
        enqueue(42)

    queue.enqueue.assert_called_once()
    args, kwargs = queue.enqueue.call_args
    assert args == (job, 42)
    assert (kwargs["retry"].max, kwargs["retry"].intervals) == (3, [10, 30, 60])


@pytest.mark.parametrize("enqueue", [enqueue_comment_email, enqueue_role_decision_email])
def test_a_redis_failure_is_logged_and_swallowed(
    mail_on: Flask, queue: MagicMock, enqueue: Enqueue, caplog: pytest.LogCaptureFixture
) -> None:
    queue.enqueue.side_effect = RedisConnectionError("redis://user:secret@cache.internal:6379 refused")

    with mail_on.app_context(), caplog.at_level(logging.ERROR):
        enqueue(5)

    assert "ConnectionError" in caplog.text
    assert "secret" not in caplog.text
    assert "cache.internal" not in caplog.text


def test_other_errors_are_not_hidden(mail_on: Flask, queue: MagicMock) -> None:
    queue.enqueue.side_effect = RuntimeError("bug")

    with mail_on.app_context(), pytest.raises(RuntimeError, match="bug"):
        enqueue_comment_email(5)


def test_the_job_paths_resolve_to_functions() -> None:
    """RQ imports the job by this string in the worker; a typo would only show up there."""
    for path in (services.COMMENT_JOB, services.ROLE_DECISION_JOB):
        assert callable(import_attribute(path))
