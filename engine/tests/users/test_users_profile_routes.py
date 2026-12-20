"""PATCH /api/users/me: edit my profile (REQ-20, REQ-69)."""

from collections.abc import Callable
from typing import Any
from unittest.mock import patch

import pytest
from flask import Flask
from flask.testing import FlaskClient
from redis.exceptions import ConnectionError as RedisConnectionError

from app.auth import lockout
from app.auth.lockout import LOGIN_MAX_FAILURES
from app.extensions import db
from app.infra.redis import get_redis
from app.users.models import User
from tests.auth.conftest import EMAIL, LOGIN_URL, PASSWORD, bearer, log_in, make_user  # noqa: F401
from tests.c1_fixtures import users_db  # noqa: F401

pytestmark = pytest.mark.integration

URL = "/api/users/me"
ME_URL = "/api/auth/me"
OTHER_EMAIL = "ana@example.com"
NEW_PASSWORD = "Another456"
WRONG_PASSWORD = "Wrong1234"


@pytest.fixture
def client(users_db: Flask) -> FlaskClient:  # noqa: F811
    return users_db.test_client()


@pytest.fixture
def token(client: FlaskClient, make_user: Callable[..., User]) -> str:  # noqa: F811
    make_user()
    return log_in(client)


def _patch(client: FlaskClient, token: str, body: dict[str, Any]) -> Any:
    return client.patch(URL, json=body, headers=bearer(token))


def _stored(column: Any) -> Any:
    db.session.expire_all()
    return db.session.scalar(db.select(column).where(User.email.in_([EMAIL, OTHER_EMAIL])).order_by(User.id).limit(1))


def _error(response: Any) -> dict[str, Any]:
    error: dict[str, Any] = response.get_json()["error"]
    return error


def _fails_key(email: str = EMAIL) -> str:
    return f"auth:login:fails:{lockout.email_hash(email)}"


# ----- authentication and request shape -----


def test_without_a_token_is_401(client: FlaskClient) -> None:
    response = client.patch(URL, json={"first_name": "Nikola"})
    assert response.status_code == 401


def test_response_is_not_cacheable(client: FlaskClient, token: str) -> None:
    assert _patch(client, token, {}).headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("body", [b"", b"[]", b"not json", b'"text"'])
def test_body_that_is_not_a_json_object_is_400(client: FlaskClient, token: str, body: bytes) -> None:
    response = client.patch(URL, data=body, headers=bearer(token))
    assert response.status_code == 400
    assert _error(response)["code"] == "BAD_REQUEST"


def test_empty_object_changes_nothing(client: FlaskClient, token: str) -> None:
    response = _patch(client, token, {})
    assert response.status_code == 200
    assert response.get_json()["data"]["user"]["email"] == EMAIL


@pytest.mark.parametrize(
    ("body", "fields"),
    [
        ({"role": "admin"}, {"role"}),
        ({"avatar_url": "/api/images/1"}, {"avatar_url"}),
        ({"id": 99}, {"id"}),
        ({"first_name": None}, {"first_name"}),
        ({"first_name": "   "}, {"first_name"}),
        ({"first_name": "x" * 51}, {"first_name"}),
        ({"birth_date": "2999-01-01"}, {"birth_date"}),
        ({"birth_date": "17.05.1994"}, {"birth_date"}),
        ({"gender": "x"}, {"gender"}),
        ({"country": "Sr\x00bija"}, {"country"}),
        ({"street": "", "street_number": "y" * 21}, {"street", "street_number"}),
        ({"email": "nope"}, {"email"}),
        ({"password": NEW_PASSWORD}, {"current_password"}),
        ({"current_password": ""}, {"current_password"}),
        ({"current_password": PASSWORD, "password": "short"}, {"password"}),
        ({"current_password": PASSWORD, "password": "onlyletters"}, {"password"}),
    ],
)
def test_invalid_body_is_422_and_nothing_changes(
    client: FlaskClient, token: str, body: dict[str, Any], fields: set[str]
) -> None:
    response = _patch(client, token, body)
    assert response.status_code == 422
    assert _error(response)["code"] == "VALIDATION_ERROR"
    assert set(_error(response)["details"]) == fields
    assert _stored(User.first_name) == "Marko"
    assert _stored(User.role) == "hiker"


# ----- plain profile fields -----


def test_profile_fields_are_changed_and_stored(client: FlaskClient, token: str) -> None:
    body = {
        "first_name": "  Nikola ",
        "last_name": "Nikolić",
        "birth_date": "1990-01-02",
        "gender": "other",
        "country": "Hrvatska",
        "street": "Ilica",
        "street_number": "7",
    }
    response = _patch(client, token, body)
    assert response.status_code == 200
    user = response.get_json()["data"]["user"]
    assert user["first_name"] == "Nikola"  # trimmed
    assert (user["last_name"], user["birth_date"], user["gender"]) == ("Nikolić", "1990-01-02", "other")
    assert (user["country"], user["street"], user["street_number"]) == ("Hrvatska", "Ilica", "7")
    assert user["role"] == "hiker"
    assert "password_hash" not in user
    assert client.get(ME_URL, headers=bearer(token)).get_json()["data"]["user"] == user


def test_plain_change_needs_no_password_and_keeps_the_token(client: FlaskClient, token: str) -> None:
    assert _patch(client, token, {"first_name": "Nikola"}).status_code == 200
    assert client.get(ME_URL, headers=bearer(token)).status_code == 200


def test_same_email_in_other_case_needs_no_password(client: FlaskClient, token: str) -> None:
    response = _patch(client, token, {"email": EMAIL.upper(), "first_name": "Nikola"})
    assert response.status_code == 200
    assert response.get_json()["data"]["user"]["email"] == EMAIL


# ----- email change -----


def test_email_change_needs_the_current_password(client: FlaskClient, token: str) -> None:
    response = _patch(client, token, {"email": OTHER_EMAIL})
    assert response.status_code == 422
    assert set(_error(response)["details"]) == {"current_password"}
    assert _stored(User.email) == EMAIL


def test_email_change_with_wrong_password_is_422_and_counts_as_a_failed_attempt(
    client: FlaskClient, token: str
) -> None:
    response = _patch(client, token, {"email": OTHER_EMAIL, "current_password": WRONG_PASSWORD})
    assert response.status_code == 422
    assert set(_error(response)["details"]) == {"current_password"}
    assert _stored(User.email) == EMAIL
    assert get_redis().get(_fails_key()) == "1"


def test_email_change_with_the_right_password_moves_the_login(client: FlaskClient, token: str) -> None:
    response = _patch(client, token, {"email": " Ana@Example.com ", "current_password": PASSWORD})
    assert response.status_code == 200
    assert response.get_json()["data"]["user"]["email"] == OTHER_EMAIL
    assert client.get(ME_URL, headers=bearer(token)).status_code == 200  # an email change keeps the session
    assert client.post(LOGIN_URL, json={"email": EMAIL, "password": PASSWORD}).status_code == 401
    assert client.post(LOGIN_URL, json={"email": OTHER_EMAIL, "password": PASSWORD}).status_code == 200


def test_right_current_password_forgets_earlier_failures(client: FlaskClient, token: str) -> None:
    _patch(client, token, {"email": OTHER_EMAIL, "current_password": WRONG_PASSWORD})
    _patch(client, token, {"email": OTHER_EMAIL, "current_password": PASSWORD})
    assert get_redis().get(_fails_key()) is None
    assert get_redis().get(_fails_key(OTHER_EMAIL)) is None


def test_email_of_another_account_is_409(
    client: FlaskClient,
    token: str,
    make_user: Callable[..., User],  # noqa: F811
) -> None:
    make_user(OTHER_EMAIL)
    response = _patch(client, token, {"email": OTHER_EMAIL, "first_name": "Nikola", "current_password": PASSWORD})
    assert response.status_code == 409
    assert _error(response)["code"] == "CONFLICT"
    assert _stored(User.email) == EMAIL
    assert _stored(User.first_name) == "Marko"  # the whole change is rolled back


# ----- password change -----


def test_password_change_needs_the_current_password(client: FlaskClient, token: str) -> None:
    response = _patch(client, token, {"password": NEW_PASSWORD})
    assert response.status_code == 422
    assert set(_error(response)["details"]) == {"current_password"}


def test_password_change_with_wrong_current_password_is_422(client: FlaskClient, token: str) -> None:
    response = _patch(client, token, {"password": NEW_PASSWORD, "current_password": WRONG_PASSWORD})
    assert response.status_code == 422
    assert set(_error(response)["details"]) == {"current_password"}
    assert client.post(LOGIN_URL, json={"email": EMAIL, "password": PASSWORD}).status_code == 200
    assert client.get(ME_URL, headers=bearer(token)).status_code == 200


def test_password_change_stands_when_the_token_cannot_be_revoked(client: FlaskClient, token: str) -> None:
    body = {"current_password": PASSWORD, "password": NEW_PASSWORD}
    with patch("app.auth.services.tokens.revoke", side_effect=RedisConnectionError("redis down")):
        assert _patch(client, token, body).status_code == 200
    assert client.post(LOGIN_URL, json={"email": EMAIL, "password": NEW_PASSWORD}).status_code == 200


def test_password_change_logs_this_token_out_and_switches_the_password(client: FlaskClient, token: str) -> None:
    response = _patch(client, token, {"password": NEW_PASSWORD, "current_password": PASSWORD})
    assert response.status_code == 200
    assert "password" not in str(response.get_json())
    assert client.get(ME_URL, headers=bearer(token)).status_code == 401
    assert client.post(LOGIN_URL, json={"email": EMAIL, "password": PASSWORD}).status_code == 401
    assert client.post(LOGIN_URL, json={"email": EMAIL, "password": NEW_PASSWORD}).status_code == 200


def test_password_is_stored_as_an_argon2id_hash(client: FlaskClient, token: str) -> None:
    _patch(client, token, {"password": NEW_PASSWORD, "current_password": PASSWORD})
    stored = _stored(User.password_hash)
    assert stored.startswith("$argon2id$")
    assert NEW_PASSWORD not in stored


def test_password_and_profile_fields_change_together(client: FlaskClient, token: str) -> None:
    body = {"first_name": "Nikola", "password": NEW_PASSWORD, "current_password": PASSWORD}
    assert _patch(client, token, body).status_code == 200
    assert _stored(User.first_name) == "Nikola"


# ----- guessing the current password with a stolen token -----


def test_wrong_current_passwords_lock_the_account_like_the_login(client: FlaskClient, token: str) -> None:
    body = {"password": NEW_PASSWORD, "current_password": WRONG_PASSWORD}
    statuses = [_patch(client, token, body).status_code for _ in range(LOGIN_MAX_FAILURES)]
    assert statuses == [422] * (LOGIN_MAX_FAILURES - 1) + [423]
    locked = _patch(client, token, {"password": NEW_PASSWORD, "current_password": PASSWORD})
    assert locked.status_code == 423  # even the right password is refused now
    assert _error(locked)["code"] == "ACCOUNT_LOCKED"
    assert _error(locked)["retry_after_seconds"] > 0
    assert client.post(LOGIN_URL, json={"email": EMAIL, "password": PASSWORD}).status_code == 423
    assert client.post(LOGIN_URL, json={"email": EMAIL, "password": PASSWORD}).get_json()["error"]["code"] == (
        "ACCOUNT_LOCKED"
    )


def test_plain_changes_are_not_counted(client: FlaskClient, token: str) -> None:
    for _ in range(LOGIN_MAX_FAILURES + 2):
        assert _patch(client, token, {"first_name": "Nikola"}).status_code == 200
    assert get_redis().get(_fails_key()) is None


# ----- the account disappears -----


def test_deleted_account_is_401(client: FlaskClient, token: str) -> None:
    db.session.execute(db.delete(User))
    db.session.commit()
    assert _patch(client, token, {"first_name": "Nikola"}).status_code == 401
