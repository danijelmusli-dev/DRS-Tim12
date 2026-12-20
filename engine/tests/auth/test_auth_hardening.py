"""Edge cases found in the T-1.2 review: concurrency, failing services, odd tokens, caching headers (REQ-08 to REQ-11)."""

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from unittest.mock import patch

import jwt
import pytest
from argon2 import PasswordHasher
from flask import Flask
from flask.testing import FlaskClient
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from app.auth import lockout, services, tokens
from app.auth.lockout import LOGIN_LOCK_SECONDS, LOGIN_MAX_FAILURES
from app.common.errors import AccountLocked, ServiceUnavailable
from app.extensions import db
from app.infra.redis import get_redis
from app.users.models import User
from tests.auth.conftest import EMAIL, LOGIN_URL, PASSWORD, bearer, log_in

ME_URL = "/api/auth/me"
LOGOUT_URL = "/api/auth/logout"
SECRET = "unit-test-secret-that-is-long-enough-0123456789"
WRONG_PASSWORD = "Wrong1234"
PARALLEL_ATTEMPTS = 12


def _fails_key(email: str = EMAIL) -> str:
    return f"auth:login:fails:{lockout.email_hash(email)}"


def _lock_key(email: str = EMAIL) -> str:
    return f"auth:login:lock:{lockout.email_hash(email)}"


def _attempt(client: FlaskClient, password: str = WRONG_PASSWORD, email: str = EMAIL) -> Any:
    return client.post(LOGIN_URL, json={"email": email, "password": password})


def _encode(payload: dict[str, object], algorithm: str = "HS256") -> str:
    return jwt.encode(payload, SECRET, algorithm=algorithm)


def _claims(**overrides: object) -> dict[str, object]:
    now = int(time.time())
    claims: dict[str, object] = {
        "sub": "1",
        "jti": "hardening",
        "iat": now,
        "nbf": now,
        "exp": now + 600,
        "type": "access",
        "fresh": False,
    }
    claims.update(overrides)
    return {key: value for key, value in claims.items() if value is not None}


def _valid_token(app: Flask) -> str:
    from flask_jwt_extended import create_access_token

    with app.app_context():
        value: str = create_access_token(identity="1")
        return value


# ----- odd tokens (rejected before any service is needed) -----


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(_encode(_claims(), "HS384"), id="hs384"),
        pytest.param(_encode(_claims(), "HS512"), id="hs512"),
        pytest.param(_encode(_claims(nbf=int(time.time()) + 3600)), id="not-valid-yet"),
        pytest.param(_encode(_claims(exp=None)), id="no-exp"),
        pytest.param(_encode(_claims(exp="soon")), id="string-exp"),
        pytest.param(_encode(_claims(sub=1)), id="int-sub"),
        pytest.param(_encode(_claims(sub=None)), id="no-sub"),
    ],
)
def test_odd_tokens_are_401(client: FlaskClient, token: str) -> None:
    response = client.get(ME_URL, headers=bearer(token))
    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "UNAUTHORIZED"


# ----- services that are down -----


def test_logout_with_redis_down_is_503(app: Flask, client: FlaskClient) -> None:
    response = client.post(LOGOUT_URL, headers=bearer(_valid_token(app)))
    assert response.status_code == 503


def test_socket_token_check_with_redis_down_raises_service_unavailable(app: Flask) -> None:
    with app.app_context(), pytest.raises(ServiceUnavailable):
        services.verify_socket_token(_valid_token(app))


def test_socket_token_check_with_database_down_raises_service_unavailable(app: Flask) -> None:
    token = _valid_token(app)
    broken = OperationalError("SELECT 1", {}, Exception("down"))
    with (
        app.app_context(),
        patch.object(tokens, "is_revoked", return_value=False),
        patch.object(db.session, "scalar", side_effect=broken),
        pytest.raises(ServiceUnavailable),
    ):
        services.verify_socket_token(token)


@pytest.mark.integration
def test_redis_failing_in_the_middle_of_login_gives_503_and_no_token(
    make_user: Callable[..., User], integration_client: FlaskClient
) -> None:
    make_user()
    with patch.object(lockout, "clear_failures", side_effect=RedisConnectionError("down")):
        response = _attempt(integration_client, PASSWORD)
    assert response.status_code == 503
    assert "access_token" not in response.get_data(as_text=True)


# ----- the lock under parallel requests -----


@pytest.mark.integration
def test_parallel_attempts_cannot_get_past_the_limit(make_user: Callable[..., User], integration_app: Flask) -> None:
    make_user()

    def one_attempt(_: int) -> bool:
        with integration_app.app_context():
            try:
                lockout.count_attempt(EMAIL)
            except AccountLocked:
                return False
            return True

    with ThreadPoolExecutor(max_workers=PARALLEL_ATTEMPTS) as pool:
        counted = list(pool.map(one_attempt, range(PARALLEL_ATTEMPTS)))
    assert sum(counted) == LOGIN_MAX_FAILURES
    assert get_redis().ttl(_lock_key()) > 0


@pytest.mark.integration
def test_later_failures_do_not_extend_the_counter_ttl(
    make_user: Callable[..., User], integration_client: FlaskClient
) -> None:
    make_user()
    _attempt(integration_client)
    redis = get_redis()
    redis.expire(_fails_key(), 100)
    _attempt(integration_client)
    assert redis.get(_fails_key()) == "2"
    assert 0 < redis.ttl(_fails_key()) <= 100


@pytest.mark.integration
def test_a_real_lock_expiry_starts_a_fresh_counter(
    make_user: Callable[..., User], integration_client: FlaskClient
) -> None:
    make_user()
    for _ in range(LOGIN_MAX_FAILURES):
        _attempt(integration_client)
    get_redis().expire(_lock_key(), 1)
    time.sleep(1.5)
    assert _attempt(integration_client).status_code == 401
    assert get_redis().get(_fails_key()) == "1"
    assert _attempt(integration_client, PASSWORD).status_code == 200


@pytest.mark.integration
def test_the_lock_check_ignores_the_letter_case_of_a_direct_call(
    make_user: Callable[..., User], integration_app: Flask
) -> None:
    make_user()
    with pytest.raises(Exception, match="Invalid email or password"):
        services.login(" MARKO@Example.com ", WRONG_PASSWORD)
    assert get_redis().get(_fails_key()) == "1"


@pytest.mark.integration
def test_locked_account_reports_the_remaining_time(
    make_user: Callable[..., User], integration_client: FlaskClient
) -> None:
    make_user()
    for _ in range(LOGIN_MAX_FAILURES):
        _attempt(integration_client)
    get_redis().expire(_lock_key(), 120)
    response = _attempt(integration_client, PASSWORD)
    assert response.status_code == 423
    assert 0 < response.get_json()["error"]["retry_after_seconds"] <= 120
    assert LOGIN_LOCK_SECONDS > 120


# ----- the dummy hash and the hash upgrade -----


@pytest.mark.integration
def test_dummy_hash_is_not_built_again_for_an_unknown_email(users_db: Flask, integration_client: FlaskClient) -> None:
    with patch.object(services, "hash_password") as hash_password:
        assert _attempt(integration_client, email="nobody@example.com").status_code == 401
    hash_password.assert_not_called()


@pytest.mark.integration
def test_failing_hash_upgrade_still_logs_in_and_keeps_the_old_hash(
    make_user: Callable[..., User], integration_client: FlaskClient
) -> None:
    user = make_user()
    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(PASSWORD)
    user.password_hash = weak
    db.session.commit()
    with patch.object(db.session, "execute", side_effect=SQLAlchemyError("boom")):
        response = _attempt(integration_client, PASSWORD)
    assert response.status_code == 200
    db.session.expire_all()
    stored = db.session.get(User, user.id)
    assert stored is not None
    assert stored.password_hash == weak


@pytest.mark.integration
def test_hash_upgrade_does_not_overwrite_a_password_changed_meanwhile(
    make_user: Callable[..., User], integration_app: Flask
) -> None:
    user = make_user()
    weak = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash(PASSWORD)
    user.password_hash = weak
    db.session.commit()
    verified_hash = user.password_hash  # what the login verified
    changed = "$argon2id$changed-in-the-meantime"
    db.session.execute(
        db.update(User)
        .where(User.id == user.id)
        .values(password_hash=changed)
        .execution_options(synchronize_session=False)
    )
    assert user.password_hash == verified_hash
    services._upgrade_password_hash(user, PASSWORD)
    db.session.expire_all()
    stored = db.session.get(User, user.id)
    assert stored is not None
    assert stored.password_hash == changed


# ----- tokens with a database -----


@pytest.mark.integration
def test_lower_case_bearer_scheme_is_accepted(make_user: Callable[..., User], integration_client: FlaskClient) -> None:
    make_user()
    token = log_in(integration_client)
    assert integration_client.get(ME_URL, headers={"Authorization": f"bearer {token}"}).status_code == 200


@pytest.mark.integration
def test_a_role_that_does_not_exist_is_401(make_user: Callable[..., User], integration_client: FlaskClient) -> None:
    make_user()
    token = log_in(integration_client)
    with patch.object(db.session, "scalar", return_value="superuser"):
        assert integration_client.get(ME_URL, headers=bearer(token)).status_code == 401


@pytest.mark.integration
def test_me_is_401_when_the_user_vanishes_after_the_token_check(
    make_user: Callable[..., User], integration_client: FlaskClient
) -> None:
    make_user()
    token = log_in(integration_client)
    with patch("app.auth.routes.get_user", return_value=None):
        assert integration_client.get(ME_URL, headers=bearer(token)).status_code == 401


# ----- responses are never cached -----


@pytest.mark.integration
def test_auth_responses_are_not_cacheable(make_user: Callable[..., User], integration_client: FlaskClient) -> None:
    make_user()
    responses = [
        _attempt(integration_client, PASSWORD),
        _attempt(integration_client),
        integration_client.post(LOGIN_URL, json={}),
        integration_client.get(ME_URL, headers=bearer(log_in(integration_client))),
        integration_client.get(ME_URL),
    ]
    assert [response.headers.get("Cache-Control") for response in responses] == ["no-store"] * len(responses)
