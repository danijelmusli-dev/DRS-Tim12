"""Token checks, logout, ``GET /api/auth/me`` and the Socket.IO token (REQ-08, REQ-11, REQ-15)."""

import logging
import time
from collections.abc import Callable
from datetime import timedelta

import jwt
import pytest
from flask import Flask
from flask.testing import FlaskClient
from flask_jwt_extended import create_access_token, create_refresh_token

from app.auth.decorators import login_required, role_required
from app.auth.services import verify_socket_token
from app.auth.tokens import decode_access_token
from app.auth.types import AuthenticatedUser
from app.extensions import db
from app.infra.redis import get_redis
from app.users.models import User
from tests.auth.conftest import EMAIL, PASSWORD, bearer, log_in

ME_URL = "/api/auth/me"
LOGOUT_URL = "/api/auth/logout"
SECRET = "unit-test-secret-that-is-long-enough-0123456789"


def _token(app: Flask, **kwargs: object) -> str:
    with app.app_context():
        value: str = create_access_token(identity=str(kwargs.pop("identity", 1)), **kwargs)  # type: ignore[arg-type]
        return value


def _forged(payload_overrides: dict[str, object], key: str = SECRET, algorithm: str = "HS256") -> str:
    now = int(time.time())
    payload = {"sub": "1", "jti": "forged", "iat": now, "nbf": now, "exp": now + 600, "type": "access", "fresh": False}
    return jwt.encode({**payload, **payload_overrides}, key, algorithm=algorithm)


# ----- bad tokens (no database needed: they fail before the user lookup) -----


@pytest.mark.parametrize("path", [ME_URL, LOGOUT_URL])
@pytest.mark.parametrize("header", [None, "", "Bearer", "Bearer ", "Basic abc", "Token abc", "Bearer a b", "abc"])
def test_missing_or_malformed_header_is_401(client: FlaskClient, path: str, header: str | None) -> None:
    headers = {} if header is None else {"Authorization": header}
    response = client.open(path, method="GET" if path == ME_URL else "POST", headers=headers)
    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "UNAUTHORIZED"


def test_garbage_token_is_401(client: FlaskClient) -> None:
    assert client.get(ME_URL, headers=bearer("not-a-jwt")).status_code == 401


def test_expired_token_is_401(app: Flask, client: FlaskClient) -> None:
    token = _token(app, expires_delta=timedelta(seconds=-5))
    assert client.get(ME_URL, headers=bearer(token)).status_code == 401


def test_token_signed_with_another_key_is_401(client: FlaskClient) -> None:
    token = _forged({}, key="another-secret-that-is-long-enough-0123456789")
    assert client.get(ME_URL, headers=bearer(token)).status_code == 401


def test_unsigned_token_is_401(client: FlaskClient) -> None:
    token = jwt.encode({"sub": "1", "jti": "x", "type": "access", "exp": int(time.time()) + 600}, None, "none")
    assert client.get(ME_URL, headers=bearer(token)).status_code == 401


def test_refresh_token_is_not_accepted(app: Flask, client: FlaskClient) -> None:
    with app.app_context():
        token = create_refresh_token(identity="1")
    assert client.get(ME_URL, headers=bearer(token)).status_code == 401


@pytest.mark.parametrize("subject", ["abc", "-1", "1.5", "", "9" * 40, "١٢٣", "1 "])
def test_token_whose_subject_is_not_a_user_id_is_401(app: Flask, client: FlaskClient, subject: str) -> None:
    assert client.get(ME_URL, headers=bearer(_token(app, identity=subject))).status_code == 401


def test_token_without_a_jti_is_401(client: FlaskClient) -> None:
    now = int(time.time())
    token = jwt.encode({"sub": "1", "iat": now, "exp": now + 600, "type": "access"}, SECRET, "HS256")
    assert client.get(ME_URL, headers=bearer(token)).status_code == 401


def test_redis_down_refuses_even_a_valid_token_with_503(app: Flask, client: FlaskClient) -> None:
    response = client.get(ME_URL, headers=bearer(_token(app)))
    assert response.status_code == 503
    assert response.get_json()["error"]["code"] == "SERVICE_UNAVAILABLE"


def test_socket_token_that_is_not_a_string_or_is_garbage_is_refused(app: Flask) -> None:
    with app.app_context():
        assert verify_socket_token(None) is None
        assert verify_socket_token("") is None
        assert verify_socket_token("not-a-jwt") is None
        assert verify_socket_token(123) is None  # type: ignore[arg-type]


# ----- with a real database and Redis -----


@pytest.mark.integration
def test_me_returns_the_logged_in_user(make_user: Callable[..., User], integration_client: FlaskClient) -> None:
    user = make_user()
    response = integration_client.get(ME_URL, headers=bearer(log_in(integration_client)))
    assert response.status_code == 200
    data = response.get_json()["data"]["user"]
    assert data["id"] == user.id
    assert data["email"] == EMAIL
    assert "password_hash" not in data


@pytest.mark.integration
def test_logout_revokes_the_token_until_its_expiry(
    make_user: Callable[..., User], integration_client: FlaskClient
) -> None:
    make_user()
    token = log_in(integration_client)
    claims = decode_access_token(token)
    assert integration_client.get(ME_URL, headers=bearer(token)).status_code == 200
    response = integration_client.post(LOGOUT_URL, headers=bearer(token))
    assert response.status_code == 204
    assert response.data == b""
    ttl = get_redis().ttl(f"auth:blacklist:{claims.jti}")
    assert 3600 - 10 <= ttl <= 3600
    assert integration_client.get(ME_URL, headers=bearer(token)).status_code == 401
    assert integration_client.post(LOGOUT_URL, headers=bearer(token)).status_code == 401


@pytest.mark.integration
def test_logout_revokes_only_that_token(make_user: Callable[..., User], integration_client: FlaskClient) -> None:
    make_user()
    first = log_in(integration_client)
    second = log_in(integration_client)
    integration_client.post(LOGOUT_URL, headers=bearer(first))
    assert integration_client.get(ME_URL, headers=bearer(second)).status_code == 200


@pytest.mark.integration
def test_deleted_user_is_logged_out_at_once(make_user: Callable[..., User], integration_client: FlaskClient) -> None:
    user = make_user()
    token = log_in(integration_client)
    db.session.delete(user)
    db.session.commit()
    assert integration_client.get(ME_URL, headers=bearer(token)).status_code == 401


@pytest.mark.integration
def test_role_is_read_from_the_database_on_every_request(
    make_user: Callable[..., User], integration_app: Flask, integration_client: FlaskClient
) -> None:
    @integration_app.get("/_test/authors")
    @role_required("author")
    def authors_only() -> str:
        return "ok"

    user = make_user()
    token = log_in(integration_client)
    assert integration_client.get("/_test/authors", headers=bearer(token)).status_code == 403
    user.role = "author"
    db.session.commit()
    assert integration_client.get("/_test/authors", headers=bearer(token)).status_code == 200
    assert integration_client.get(ME_URL, headers=bearer(token)).get_json()["data"]["user"]["role"] == "author"


@pytest.mark.integration
def test_login_required_exposes_the_user_with_the_database_role(
    make_user: Callable[..., User], integration_app: Flask, integration_client: FlaskClient
) -> None:
    from app.auth.decorators import get_current_user

    @integration_app.get("/_test/who")
    @login_required
    def who() -> str:
        current = get_current_user()
        return f"{current.id}:{current.role}"

    user = make_user(role="admin")
    response = integration_client.get("/_test/who", headers=bearer(log_in(integration_client)))
    assert response.get_data(as_text=True) == f"{user.id}:admin"


@pytest.mark.integration
def test_socket_token_is_checked_like_a_request_token(
    make_user: Callable[..., User], integration_client: FlaskClient
) -> None:
    user = make_user(role="author")
    token = log_in(integration_client)
    assert verify_socket_token(token) == AuthenticatedUser(id=user.id, role="author")
    integration_client.post(LOGOUT_URL, headers=bearer(token))
    assert verify_socket_token(token) is None


@pytest.mark.integration
def test_socket_token_of_a_deleted_user_is_refused(
    make_user: Callable[..., User], integration_client: FlaskClient
) -> None:
    user = make_user()
    token = log_in(integration_client)
    db.session.delete(user)
    db.session.commit()
    assert verify_socket_token(token) is None


@pytest.mark.integration
def test_logs_never_contain_the_token(
    make_user: Callable[..., User], integration_client: FlaskClient, caplog: pytest.LogCaptureFixture
) -> None:
    make_user()
    token = log_in(integration_client)
    with caplog.at_level(logging.DEBUG):
        integration_client.post(LOGOUT_URL, headers=bearer(token))
        integration_client.get(ME_URL, headers=bearer(token))
        integration_client.get(ME_URL, headers=bearer(token + "x"))
    assert token not in caplog.text
    assert PASSWORD not in caplog.text
