"""POST /api/auth/login: credentials, failed-attempt lock and fail-closed behaviour (REQ-08, REQ-09, REQ-10)."""

import logging
from collections.abc import Callable
from typing import Any
from unittest.mock import patch

import pytest
from argon2 import PasswordHasher
from flask import Flask
from flask.testing import FlaskClient
from flask_jwt_extended import decode_token

from app.auth import lockout
from app.auth.lockout import LOGIN_LOCK_SECONDS, LOGIN_MAX_FAILURES
from app.auth.passwords import needs_rehash
from app.extensions import db
from app.infra.redis import get_redis
from app.users.models import User
from tests.auth.conftest import EMAIL, LOGIN_URL, PASSWORD


def _fails_key(email: str = EMAIL) -> str:
    return f"auth:login:fails:{lockout.email_hash(email)}"


def _lock_key(email: str = EMAIL) -> str:
    return f"auth:login:lock:{lockout.email_hash(email)}"


WRONG_PASSWORD = "Wrong1234"


def _attempt(client: FlaskClient, password: str = WRONG_PASSWORD, email: str = EMAIL) -> Any:
    return client.post(LOGIN_URL, json={"email": email, "password": password})


# ----- request validation (no services needed) -----


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"email": EMAIL},
        {"password": PASSWORD},
        {"email": "nope", "password": PASSWORD},
        {"email": EMAIL, "password": ""},
        {"email": EMAIL, "password": "x" * 129},
        {"email": EMAIL, "password": "ab\x00c"},
        {"email": EMAIL, "password": 12345678},
        {"email": None, "password": PASSWORD},
        {"email": EMAIL, "password": PASSWORD, "role": "admin"},
    ],
)
def test_malformed_login_is_422_and_nothing_is_counted(client: FlaskClient, body: dict[str, Any]) -> None:
    with patch("app.auth.routes.services.login") as login:
        response = client.post(LOGIN_URL, json=body)
    assert response.status_code == 422
    assert response.get_json()["error"]["code"] == "VALIDATION_ERROR"
    login.assert_not_called()


@pytest.mark.parametrize("body", [b"", b"not json", b"[]", b"null"])
def test_login_body_that_is_not_an_object_is_400(client: FlaskClient, body: bytes) -> None:
    response = client.post(LOGIN_URL, data=body, content_type="application/json")
    assert response.status_code == 400


def test_login_with_redis_down_fails_closed_with_503(client: FlaskClient) -> None:
    response = _attempt(client, PASSWORD)
    assert response.status_code == 503
    assert response.get_json()["error"]["code"] == "SERVICE_UNAVAILABLE"


# ----- successful login -----


@pytest.mark.integration
def test_login_returns_a_token_and_the_user(make_user: Callable[..., User], integration_client: FlaskClient) -> None:
    user = make_user()
    response = _attempt(integration_client, PASSWORD)
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["token_type"] == "Bearer"
    assert data["expires_in"] == 3600
    assert data["user"]["id"] == user.id
    assert data["user"]["email"] == EMAIL
    assert "password_hash" not in data["user"]
    assert "password" not in data["user"]


@pytest.mark.integration
def test_token_carries_only_the_id_and_a_jti(make_user: Callable[..., User], integration_client: FlaskClient) -> None:
    user = make_user(role="admin")
    token = _attempt(integration_client, PASSWORD).get_json()["data"]["access_token"]
    claims = decode_token(token)
    assert claims["sub"] == str(user.id)
    assert claims["jti"]
    assert claims["exp"] - claims["iat"] == 3600
    assert "role" not in claims
    assert EMAIL not in str(claims)


@pytest.mark.integration
@pytest.mark.parametrize("typed", ["MARKO@Example.COM", "  marko@example.com  "])
def test_email_is_trimmed_and_case_insensitive(
    make_user: Callable[..., User], integration_client: FlaskClient, typed: str
) -> None:
    make_user()
    assert _attempt(integration_client, PASSWORD, typed).status_code == 200


@pytest.mark.integration
def test_each_login_gets_its_own_token(make_user: Callable[..., User], integration_client: FlaskClient) -> None:
    make_user()
    first = _attempt(integration_client, PASSWORD).get_json()["data"]["access_token"]
    second = _attempt(integration_client, PASSWORD).get_json()["data"]["access_token"]
    assert decode_token(first)["jti"] != decode_token(second)["jti"]


# ----- wrong credentials -----


@pytest.mark.integration
def test_wrong_password_and_unknown_email_look_the_same(
    make_user: Callable[..., User], integration_client: FlaskClient
) -> None:
    make_user()
    wrong_password = _attempt(integration_client, "Wrong1234")
    unknown_email = _attempt(integration_client, "Wrong1234", "nobody@example.com")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.get_json() == unknown_email.get_json()
    assert wrong_password.get_json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.integration
def test_unknown_email_is_checked_against_a_dummy_hash(users_db: Flask, integration_client: FlaskClient) -> None:
    with patch("app.auth.services.verify_password", return_value=False) as verify:
        _attempt(integration_client, "Wrong1234", "nobody@example.com")
    verify.assert_called_once()
    assert verify.call_args.args[0].startswith("$argon2id$")


# ----- lock after repeated failures (REQ-10) -----


@pytest.mark.integration
def test_third_failure_locks_and_a_correct_password_is_then_refused(
    make_user: Callable[..., User], integration_client: FlaskClient
) -> None:
    make_user()
    for _ in range(LOGIN_MAX_FAILURES - 1):
        assert _attempt(integration_client).status_code == 401
    third = _attempt(integration_client)
    assert third.status_code == 423
    assert third.get_json()["error"]["code"] == "ACCOUNT_LOCKED"
    assert third.get_json()["error"]["retry_after_seconds"] == LOGIN_LOCK_SECONDS
    fourth = _attempt(integration_client, PASSWORD)
    assert fourth.status_code == 423
    assert 0 < fourth.get_json()["error"]["retry_after_seconds"] <= LOGIN_LOCK_SECONDS


@pytest.mark.integration
def test_lock_has_a_ttl_and_the_counter_is_gone(
    make_user: Callable[..., User], integration_client: FlaskClient
) -> None:
    make_user()
    for _ in range(LOGIN_MAX_FAILURES):
        _attempt(integration_client)
    redis = get_redis()
    assert 0 < redis.ttl(_lock_key()) <= LOGIN_LOCK_SECONDS
    assert redis.exists(_fails_key()) == 0


@pytest.mark.integration
def test_counter_always_has_a_ttl(make_user: Callable[..., User], integration_client: FlaskClient) -> None:
    make_user()
    _attempt(integration_client)
    redis = get_redis()
    assert redis.get(_fails_key()) == "1"
    assert 0 < redis.ttl(_fails_key()) <= LOGIN_LOCK_SECONDS


@pytest.mark.integration
def test_unknown_emails_are_counted_and_locked_too(users_db: Flask, integration_client: FlaskClient) -> None:
    for _ in range(LOGIN_MAX_FAILURES):
        _attempt(integration_client, email="nobody@example.com")
    assert _attempt(integration_client, email="nobody@example.com").status_code == 423


@pytest.mark.integration
def test_attempts_for_one_email_share_a_counter_whatever_the_spelling(
    make_user: Callable[..., User], integration_client: FlaskClient
) -> None:
    make_user()
    _attempt(integration_client, email="MARKO@example.com")
    _attempt(integration_client, email=" marko@Example.com ")
    assert _attempt(integration_client, email=EMAIL).status_code == 423


@pytest.mark.integration
def test_other_accounts_are_not_affected_by_a_lock(
    make_user: Callable[..., User], integration_client: FlaskClient
) -> None:
    make_user()
    make_user("other@example.com")
    for _ in range(LOGIN_MAX_FAILURES):
        _attempt(integration_client)
    assert _attempt(integration_client, PASSWORD, "other@example.com").status_code == 200


@pytest.mark.integration
def test_success_before_the_limit_resets_the_counter(
    make_user: Callable[..., User], integration_client: FlaskClient
) -> None:
    make_user()
    for _ in range(LOGIN_MAX_FAILURES - 1):
        _attempt(integration_client)
    assert _attempt(integration_client, PASSWORD).status_code == 200
    assert get_redis().exists(_fails_key()) == 0
    for _ in range(LOGIN_MAX_FAILURES - 1):
        assert _attempt(integration_client).status_code == 401


@pytest.mark.integration
def test_login_works_again_when_the_lock_expires(
    make_user: Callable[..., User], integration_client: FlaskClient
) -> None:
    make_user()
    for _ in range(LOGIN_MAX_FAILURES):
        _attempt(integration_client)
    get_redis().delete(_lock_key())  # what the TTL does after 15 minutes
    assert _attempt(integration_client, PASSWORD).status_code == 200


@pytest.mark.integration
def test_attempts_over_the_limit_that_were_already_in_flight_are_refused(
    make_user: Callable[..., User], integration_client: FlaskClient
) -> None:
    """Three attempts already counted but the lock is not set yet: a fourth, even correct, gets 423 and sets it."""
    make_user()
    get_redis().set(_fails_key(), LOGIN_MAX_FAILURES, ex=LOGIN_LOCK_SECONDS)
    assert _attempt(integration_client, PASSWORD).status_code == 423
    assert get_redis().ttl(_lock_key()) > 0
    assert get_redis().exists(_fails_key()) == 0


@pytest.mark.integration
def test_redis_keys_do_not_contain_the_email(make_user: Callable[..., User], integration_client: FlaskClient) -> None:
    make_user()
    for _ in range(LOGIN_MAX_FAILURES):
        _attempt(integration_client)
    keys = get_redis().keys("*")
    assert keys
    assert not any("marko" in key or "example" in key for key in keys)


# ----- password hash upgrade -----


@pytest.mark.integration
def test_weaker_hash_is_replaced_after_a_good_login(
    make_user: Callable[..., User], integration_client: FlaskClient
) -> None:
    user = make_user()
    weak_hash = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(PASSWORD)
    user.password_hash = weak_hash
    db.session.commit()
    assert needs_rehash(weak_hash)
    assert _attempt(integration_client, PASSWORD).status_code == 200
    db.session.expire_all()
    stored = db.session.get(User, user.id)
    assert stored is not None
    assert stored.password_hash != weak_hash
    assert not needs_rehash(stored.password_hash)
    assert _attempt(integration_client, PASSWORD).status_code == 200


@pytest.mark.integration
def test_hash_is_not_changed_by_a_failed_login(make_user: Callable[..., User], integration_client: FlaskClient) -> None:
    user = make_user()
    before = user.password_hash
    _attempt(integration_client)
    db.session.expire_all()
    assert db.session.get(User, user.id).password_hash == before  # type: ignore[union-attr]


# ----- nothing sensitive in the logs -----


@pytest.mark.integration
def test_logs_never_contain_the_email_password_or_token(
    make_user: Callable[..., User], integration_client: FlaskClient, caplog: pytest.LogCaptureFixture
) -> None:
    make_user()
    with caplog.at_level(logging.DEBUG):
        for _ in range(LOGIN_MAX_FAILURES):
            _attempt(integration_client, "Wrong1234")
        get_redis().delete(_lock_key())
        token = _attempt(integration_client, PASSWORD).get_json()["data"]["access_token"]
    for secret in (EMAIL, "example.com", "Wrong1234", PASSWORD, token):
        assert secret not in caplog.text
