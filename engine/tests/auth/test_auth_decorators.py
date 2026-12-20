"""Decorators and stubs of the auth module (module-interfaces.md, C1)."""

import pytest
from flask import Flask

from app.auth.decorators import get_current_user, login_required, role_required
from app.auth.services import verify_socket_token
from app.auth.types import ROLES, AuthenticatedUser
from app.common.errors import Forbidden, Unauthorized

PATCH_TARGET = "app.auth.decorators.authenticate_request"


@login_required
def _protected() -> str:
    return f"hello {get_current_user().id}"


@role_required("author", "admin")
def _authors_only() -> str:
    return "ok"


def _log_in_as(monkeypatch: pytest.MonkeyPatch, role: str) -> None:
    monkeypatch.setattr(PATCH_TARGET, lambda: AuthenticatedUser(id=7, role=role))  # type: ignore[arg-type]


def test_request_without_a_token_is_refused(app: Flask) -> None:
    with app.test_request_context(), pytest.raises(Unauthorized):
        _protected()


def test_login_required_passes_and_exposes_the_user(app: Flask, monkeypatch: pytest.MonkeyPatch) -> None:
    _log_in_as(monkeypatch, "hiker")
    with app.test_request_context():
        assert _protected() == "hello 7"


@pytest.mark.parametrize(("role", "allowed"), [("hiker", False), ("author", True), ("admin", True)])
def test_role_required_checks_the_role(app: Flask, monkeypatch: pytest.MonkeyPatch, role: str, allowed: bool) -> None:
    _log_in_as(monkeypatch, role)
    with app.test_request_context():
        if allowed:
            assert _authors_only() == "ok"
        else:
            with pytest.raises(Forbidden):
                _authors_only()


def test_role_required_does_not_let_admin_act_as_author(app: Flask, monkeypatch: pytest.MonkeyPatch) -> None:
    @role_required("author")
    def author_only() -> str:
        return "ok"

    _log_in_as(monkeypatch, "admin")
    with app.test_request_context(), pytest.raises(Forbidden):
        author_only()


def test_role_required_needs_a_role() -> None:
    with pytest.raises(ValueError, match="at least one role"):
        role_required()


def test_get_current_user_outside_a_view_is_a_programming_error(app: Flask) -> None:
    with app.test_request_context(), pytest.raises(RuntimeError, match="outside"):
        get_current_user()


def test_decorators_keep_the_view_name() -> None:
    assert _protected.__name__ == "_protected"
    assert _authors_only.__name__ == "_authors_only"


@pytest.mark.parametrize("token", [None, "", "not-a-jwt"])
def test_verify_socket_token_refuses_missing_and_malformed_tokens(app: Flask, token: str | None) -> None:
    with app.app_context():
        assert verify_socket_token(token) is None  # no Redis or database is touched for these


def test_roles_match_the_contract() -> None:
    assert ROLES == ("hiker", "author", "admin")


def test_role_required_rejects_unknown_roles() -> None:
    with pytest.raises(ValueError, match="unknown roles"):
        role_required("autor")  # type: ignore[arg-type]


def test_bare_role_required_is_a_programming_error() -> None:
    with pytest.raises(ValueError, match="unknown roles"):
        role_required(_protected)  # type: ignore[arg-type]


def test_role_required_without_login_is_401_not_403(app: Flask) -> None:
    with app.test_request_context(), pytest.raises(Unauthorized):
        _authors_only()


def test_stacked_decorators_work(app: Flask, monkeypatch: pytest.MonkeyPatch) -> None:
    @login_required
    @role_required("admin")
    def both() -> str:
        return "ok"

    _log_in_as(monkeypatch, "admin")
    with app.test_request_context():
        assert both() == "ok"


def test_unauthenticated_route_returns_the_error_envelope(app: Flask) -> None:
    @app.get("/_test/protected")
    @login_required
    def protected() -> str:
        return "ok"

    response = app.test_client().get("/_test/protected")
    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "UNAUTHORIZED"
