"""Helpers shared by the author request and admin tests: accounts with a role, tokens and mocked side effects."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from unittest.mock import MagicMock

from flask.testing import FlaskClient
from sqlalchemy.sql.base import Executable

from app.auth.types import Role
from app.extensions import db
from app.users.models import User
from tests.auth.conftest import bearer, log_in

ADMIN_EMAIL = "admin@example.com"
HIKER_EMAIL = "hiker@example.com"


@dataclass
class Account:
    id: int
    token: str

    @property
    def headers(self) -> dict[str, str]:
        return bearer(self.token)


@dataclass
class SideEffects:
    """Mocks of everything that leaves the process after a commit (WebSocket, email, caches)."""

    emit_to_admins: MagicMock
    emit_to_user: MagicMock
    enqueue_email: MagicMock
    invalidate_caches: MagicMock
    disconnect_user: MagicMock


def account_factory(client: FlaskClient, make_user: Callable[..., User]) -> Callable[[str, Role], Account]:
    def make(email: str, role: Role) -> Account:
        user = make_user(email=email, role=role)
        return Account(id=user.id, token=log_in(client, email))

    return make


def error_code(response: Any) -> str:
    code: str = response.get_json()["error"]["code"]
    return code


def committed_scalar(statement: Executable) -> Any:
    """Run ``statement`` on a separate connection, so it sees only what is committed (not the request's session)."""
    with db.engine.connect() as connection:
        return connection.execute(statement).scalar()
