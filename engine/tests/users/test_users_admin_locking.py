"""Row locks of account deletion and request decisions under real concurrency (two sessions in two threads).

A third connection holds a row lock so the two operations interleave in the order that used to deadlock; it is released
only when both are waiting, which ``_wait_for_lock_waiters`` checks in ``pg_stat_activity``.
"""

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, Final

import pytest
from flask import Flask
from sqlalchemy import Connection, text

from app.common.errors import Forbidden, NotFound
from app.extensions import db
from app.users import admin as admin_service
from app.users import role_requests
from app.users.models import User
from tests.auth.conftest import make_user  # noqa: F401
from tests.c1_fixtures import users_db  # noqa: F401
from tests.users.admin_helpers import SideEffects, committed_scalar

pytestmark = pytest.mark.integration

WAIT_TIMEOUT_S: Final = 10.0
POLL_INTERVAL_S: Final = 0.05
LOCK_WAITERS = text(
    "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'"
)


class _Run:
    """Run ``work`` in a thread with its own app context (so its own session) and keep the result or the error."""

    def __init__(self, app: Flask, work: Callable[[], Any]) -> None:
        self.result: Any = None
        self.error: BaseException | None = None
        self._thread = threading.Thread(target=self._target, args=(app, work), daemon=True)
        self._thread.start()

    def _target(self, app: Flask, work: Callable[[], Any]) -> None:
        with app.app_context():
            try:
                self.result = work()
            except BaseException as error:  # reported to the test thread
                self.error = error
            finally:
                db.session.remove()

    def join(self) -> None:
        self._thread.join(WAIT_TIMEOUT_S)
        assert not self._thread.is_alive(), "still blocked: the operations deadlocked or waited forever"


def _wait_for_lock_waiters(expected: int) -> None:
    deadline = time.monotonic() + WAIT_TIMEOUT_S
    while committed_scalar(LOCK_WAITERS) < expected:
        assert time.monotonic() < deadline, f"fewer than {expected} sessions ever waited for a lock"
        time.sleep(POLL_INTERVAL_S)


@contextmanager
def _row_locked(statement: str, **params: Any) -> Iterator[Connection]:
    """Hold ``SELECT ... FOR UPDATE`` on a separate connection until the block ends."""
    with db.engine.connect() as connection:
        connection.execute(text(statement), params)
        yield connection
        connection.rollback()


def test_delete_and_decision_on_the_same_user_do_not_deadlock(
    users_db: Flask,  # noqa: F811
    make_user: Callable[..., User],  # noqa: F811
    side_effects: SideEffects,
) -> None:
    deleter = make_user(email="deleter@example.com", role="admin").id
    approver = make_user(email="approver@example.com", role="admin").id
    hiker = make_user(email="hiker@example.com", role="hiker").id
    request_id = role_requests.create_author_request(hiker).id
    db.session.remove()

    with _row_locked("SELECT id FROM role_requests WHERE id = :id FOR UPDATE", id=request_id):
        # The approver locks its own row (key share) and the hiker, then waits for the request.
        approve = _Run(users_db, lambda: role_requests.approve_request(request_id, approver))
        _wait_for_lock_waiters(1)
        # The deleter locks the admin rows, then waits for the hiker the approver holds.
        delete = _Run(users_db, lambda: admin_service.delete_user(hiker, actor_id=deleter))
        _wait_for_lock_waiters(2)
    approve.join()
    delete.join()

    assert delete.error is None
    # The approval committed first; reading the admin view afterwards may find the request already deleted.
    assert approve.error is None or isinstance(approve.error, NotFound)
    assert committed_scalar(db.select(User.id).where(User.id == hiker)) is None


def test_two_admins_deleting_each_other_leave_one_admin(
    users_db: Flask,  # noqa: F811
    make_user: Callable[..., User],  # noqa: F811
    side_effects: SideEffects,
) -> None:
    first = make_user(email="a1@example.com", role="admin").id
    second = make_user(email="a2@example.com", role="admin").id
    db.session.remove()

    with _row_locked("SELECT id FROM users WHERE id = :id FOR UPDATE", id=first):
        # Both wait for the admin rows; whoever gets them first wins.
        one = _Run(users_db, lambda: admin_service.delete_user(second, actor_id=first))
        other = _Run(users_db, lambda: admin_service.delete_user(first, actor_id=second))
        _wait_for_lock_waiters(2)
    one.join()
    other.join()

    errors = [run.error for run in (one, other)]
    assert sum(error is None for error in errors) == 1
    assert sum(isinstance(error, Forbidden) for error in errors) == 1
    assert committed_scalar(db.select(db.func.count()).select_from(User).where(User.role == "admin")) == 1
