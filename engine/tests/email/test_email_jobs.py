"""The email jobs on a real PostgreSQL and Redis: queued by the decision, run in-process, sent once (REQ-18, REQ-53, REQ-63).

A real RQ worker forks, which Windows cannot do, so the job is taken from the queue and called here. The SMTP server is
a fake sender; ``tests/email/test_email_sender.py`` covers the real ``smtplib`` calls.
"""

from collections.abc import Callable, Iterator
from dataclasses import replace
from email.message import EmailMessage
from unittest.mock import patch

import pytest
from flask import Flask
from flask.testing import FlaskClient
from redis.exceptions import ConnectionError as RedisConnectionError
from rq import SimpleWorker
from rq.job import Job
from rq.timeouts import TimerDeathPenalty
from rq.utils import import_attribute

from app.email import jobs
from app.email.jobs import COMMENT_SENT_KEY, ROLE_DECISION_SENT_KEY, SENT_KEY_TTL_S
from app.email.sender import MailDeliveryError, MailRejectedError
from app.extensions import db
from app.factory import SETTINGS_KEY, get_settings
from app.infra.queue import get_queue
from app.infra.redis import get_redis
from app.users.models import User
from tests.auth.conftest import bearer, log_in
from tests.email.conftest import FakeSender

pytestmark = pytest.mark.integration

HIKER_EMAIL = "hiker@example.com"
ADMIN_EMAIL = "admin@example.com"
AUTHOR_EMAIL = "author@example.com"
COMMENTER_EMAIL = "commenter@example.com"
REQUEST_URL = "/api/users/me/author-request"
ADMIN_URL = "/api/admin/role-requests"


@pytest.fixture(autouse=True)
def _no_realtime() -> Iterator[None]:
    """The decision also pushes Socket.IO events; this file is about the email."""
    with (
        patch("app.users.role_requests.emit_to_admins"),
        patch("app.users.role_requests.emit_to_user"),
    ):
        yield


@pytest.fixture
def client(mail_app: Flask) -> FlaskClient:
    return mail_app.test_client()


@pytest.fixture
def request_id(client: FlaskClient, make_user: Callable[..., User]) -> int:
    """A pending author request of a hiker."""
    make_user(email=HIKER_EMAIL, role="hiker")
    response = client.post(REQUEST_URL, headers=bearer(log_in(client, HIKER_EMAIL)))
    assert response.status_code == 201, response.get_json()
    return int(response.get_json()["data"]["request"]["id"])


@pytest.fixture
def admin_headers(client: FlaskClient, make_user: Callable[..., User]) -> dict[str, str]:
    make_user(email=ADMIN_EMAIL, role="admin")
    return bearer(log_in(client, ADMIN_EMAIL))


def _approve(client: FlaskClient, request_id: int, headers: dict[str, str]) -> None:
    response = client.post(f"{ADMIN_URL}/{request_id}/approve", headers=headers)
    assert response.status_code == 200, response.get_json()


def _reject(client: FlaskClient, request_id: int, headers: dict[str, str], reason: str) -> None:
    response = client.post(f"{ADMIN_URL}/{request_id}/reject", headers=headers, json={"reason": reason})
    assert response.status_code == 200, response.get_json()


def _queued() -> list[Job]:
    return get_queue().jobs


def _run(job: Job) -> None:
    """What the worker does: import the job by its path and call it with the stored arguments."""
    assert job.func_name is not None
    import_attribute(job.func_name)(*job.args)


class _InProcessWorker(SimpleWorker):
    """An RQ worker that does not fork (Windows cannot) and times jobs out with a timer, not SIGALRM."""

    death_penalty_class = TimerDeathPenalty


def _work_off_the_queue(app: Flask) -> None:
    queue = get_queue()
    with app.app_context():
        _InProcessWorker([queue], connection=queue.connection).work(burst=True)


def _body(message: EmailMessage) -> str:
    return str(message.get_content())


# ----- REQ-18: the decision queues the email and does not wait for it -----


def test_a_decision_queues_one_job_and_sends_nothing_itself(
    client: FlaskClient, request_id: int, admin_headers: dict[str, str], sender: FakeSender
) -> None:
    _approve(client, request_id, admin_headers)

    (job,) = _queued()
    assert (job.func_name, job.args) == ("app.email.jobs.send_role_decision_email", (request_id,))
    assert (job.retries_left, job.retry_intervals) == (3, [10, 30, 60])
    assert sender.sent == []  # the HTTP request never waited for SMTP (REQ-63)


def test_an_rq_worker_imports_and_runs_the_job_by_its_path(
    mail_app: Flask, client: FlaskClient, request_id: int, admin_headers: dict[str, str], sender: FakeSender
) -> None:
    _approve(client, request_id, admin_headers)

    _work_off_the_queue(mail_app)

    (message,) = sender.sent
    assert message["To"] == HIKER_EMAIL
    assert _queued() == []


def test_a_failed_job_is_scheduled_for_a_retry_by_rq(
    mail_app: Flask, client: FlaskClient, request_id: int, admin_headers: dict[str, str], sender: FakeSender
) -> None:
    _approve(client, request_id, admin_headers)
    sender.fail_temporarily()

    _work_off_the_queue(mail_app)

    assert sender.sent == []
    assert get_queue().scheduled_job_registry.count == 1  # the first retry, in 10 s
    assert not get_redis().exists(ROLE_DECISION_SENT_KEY.format(request_id))


def test_an_approval_mail_goes_to_the_requester(
    client: FlaskClient, request_id: int, admin_headers: dict[str, str], sender: FakeSender
) -> None:
    _approve(client, request_id, admin_headers)

    _run(_queued()[0])

    (message,) = sender.sent
    assert message["To"] == HIKER_EMAIL
    assert message["Subject"] == "Zahtev za ulogu autora je odobren"
    assert "Zdravo Marko," in _body(message)


def test_a_rejection_mail_carries_the_reason(
    client: FlaskClient, request_id: int, admin_headers: dict[str, str], sender: FakeSender
) -> None:
    _reject(client, request_id, admin_headers, "Profil je nepotpun.")

    _run(_queued()[0])

    (message,) = sender.sent
    assert message["To"] == HIKER_EMAIL
    assert message["Subject"] == "Zahtev za ulogu autora je odbijen"
    assert "Razlog: Profil je nepotpun." in _body(message)


def test_a_decision_is_mailed_only_once(
    client: FlaskClient, request_id: int, admin_headers: dict[str, str], sender: FakeSender
) -> None:
    _approve(client, request_id, admin_headers)
    job = _queued()[0]

    _run(job)
    _run(job)  # a retry, or the same job queued twice

    assert len(sender.sent) == 1
    key = ROLE_DECISION_SENT_KEY.format(request_id)
    assert 0 < get_redis().ttl(key) <= SENT_KEY_TTL_S  # every Redis key has a TTL (redis-keys.md)


def test_a_request_that_is_still_pending_sends_nothing(request_id: int, sender: FakeSender) -> None:
    jobs.send_role_decision_email(request_id)

    assert sender.sent == []


def test_a_request_that_is_gone_sends_nothing_and_does_not_fail(mail_app: Flask, sender: FakeSender) -> None:
    jobs.send_role_decision_email(987654)

    assert sender.sent == []


def test_a_temporary_failure_is_raised_for_the_retry_and_the_retry_sends(
    client: FlaskClient, request_id: int, admin_headers: dict[str, str], sender: FakeSender
) -> None:
    _approve(client, request_id, admin_headers)
    job = _queued()[0]
    sender.fail_temporarily()

    with pytest.raises(MailDeliveryError):
        _run(job)
    assert not get_redis().exists(ROLE_DECISION_SENT_KEY.format(request_id))  # not marked as sent

    sender.error = None
    _run(job)  # RQ's retry
    assert len(sender.sent) == 1


def test_a_permanent_refusal_is_not_retried_and_logs_no_address(
    client: FlaskClient,
    request_id: int,
    admin_headers: dict[str, str],
    sender: FakeSender,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _approve(client, request_id, admin_headers)
    sender.error = MailRejectedError("SMTP server refused the recipient")

    _run(_queued()[0])  # no exception: RQ would otherwise retry

    assert sender.sent == []
    assert HIKER_EMAIL not in caplog.text
    assert "refused for good" in caplog.text
    assert not get_redis().exists(ROLE_DECISION_SENT_KEY.format(request_id))  # nothing was delivered


def test_a_redis_failure_after_the_send_does_not_send_the_mail_again(
    client: FlaskClient,
    request_id: int,
    admin_headers: dict[str, str],
    sender: FakeSender,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _approve(client, request_id, admin_headers)
    job = _queued()[0]

    with patch.object(jobs, "get_redis") as broken:
        broken.return_value.exists.return_value = 0
        broken.return_value.set.side_effect = RedisConnectionError(f"cannot reach redis for {HIKER_EMAIL}")
        _run(job)  # must not raise: RQ would retry and the mail would go out twice

    assert len(sender.sent) == 1
    assert "was sent but not marked as sent" in caplog.text
    assert "ConnectionError" in caplog.text
    assert HIKER_EMAIL not in caplog.text


def test_no_database_connection_is_held_while_smtp_works(
    client: FlaskClient,
    request_id: int,
    admin_headers: dict[str, str],
    mail_app: Flask,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _approve(client, request_id, admin_headers)
    seen: list[bool] = []

    class Probe:
        def send(self, message: EmailMessage) -> None:
            seen.append(db.session.registry.has())

    monkeypatch.setattr(jobs, "build_sender", lambda mail: Probe())

    _run(_queued()[0])

    assert seen == [False]


def test_nothing_is_queued_while_email_is_off(
    mail_app: Flask, client: FlaskClient, request_id: int, admin_headers: dict[str, str], sender: FakeSender
) -> None:
    mail_app.config["MAIL_ENABLED"] = False
    mail_app.config[SETTINGS_KEY] = replace(get_settings(mail_app), mail=None)

    _approve(client, request_id, admin_headers)

    assert _queued() == []
    jobs.send_role_decision_email(request_id)  # a job queued before the switch-off also does nothing
    assert sender.sent == []


# ----- REQ-53: the comment email -----


def test_the_trail_author_is_told_who_commented(
    make_user: Callable[..., User], make_comment: Callable[[User, User], int], sender: FakeSender
) -> None:
    author = make_user(email=AUTHOR_EMAIL, role="author")
    commenter = make_user(email=COMMENTER_EMAIL, role="hiker")
    comment_id = make_comment(author, commenter)

    jobs.send_comment_email(comment_id)

    (message,) = sender.sent
    assert message["To"] == AUTHOR_EMAIL
    assert message["Subject"] == "Novi komentar na stazi Uspon na Midžor"
    body = _body(message)
    for part in ("Marko Marković", "Lep pogled", "Preporuka za ceo grebeni deo."):
        assert part in body


def test_nobody_is_mailed_for_the_authors_own_comment(
    make_user: Callable[..., User], make_comment: Callable[[User, User], int], sender: FakeSender
) -> None:
    author = make_user(email=AUTHOR_EMAIL, role="author")
    comment_id = make_comment(author, author)

    jobs.send_comment_email(comment_id)

    assert sender.sent == []


def test_a_comment_is_mailed_only_once(
    make_user: Callable[..., User], make_comment: Callable[[User, User], int], sender: FakeSender
) -> None:
    comment_id = make_comment(make_user(email=AUTHOR_EMAIL, role="author"), make_user(email=COMMENTER_EMAIL))

    jobs.send_comment_email(comment_id)
    jobs.send_comment_email(comment_id)

    assert len(sender.sent) == 1
    assert 0 < get_redis().ttl(COMMENT_SENT_KEY.format(comment_id)) <= SENT_KEY_TTL_S


def test_a_deleted_comment_sends_nothing(mail_app: Flask, sender: FakeSender) -> None:
    jobs.send_comment_email(987654)

    assert sender.sent == []


def test_a_comment_mail_failure_is_raised_for_the_retry(
    make_user: Callable[..., User], make_comment: Callable[[User, User], int], sender: FakeSender
) -> None:
    comment_id = make_comment(make_user(email=AUTHOR_EMAIL, role="author"), make_user(email=COMMENTER_EMAIL))
    sender.fail_temporarily()

    with pytest.raises(MailDeliveryError):
        jobs.send_comment_email(comment_id)

    sender.error = None
    jobs.send_comment_email(comment_id)
    assert len(sender.sent) == 1


def test_logs_carry_ids_only(
    make_user: Callable[..., User],
    make_comment: Callable[[User, User], int],
    sender: FakeSender,
    caplog: pytest.LogCaptureFixture,
) -> None:
    comment_id = make_comment(make_user(email=AUTHOR_EMAIL, role="author"), make_user(email=COMMENTER_EMAIL))
    sender.error = MailRejectedError("SMTP server refused the recipient")

    with caplog.at_level("DEBUG"):
        jobs.send_comment_email(comment_id)

    for private in (AUTHOR_EMAIL, COMMENTER_EMAIL, "Preporuka", "Lep pogled", "Marković"):
        assert private not in caplog.text
