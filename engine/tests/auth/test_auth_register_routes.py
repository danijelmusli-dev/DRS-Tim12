"""POST /api/auth/register (REQ-12, REQ-13, REQ-69, REQ-70)."""

import json
import logging
from typing import Any
from unittest.mock import patch

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import text

from app.extensions import db

URL = "/api/auth/register"
BODY: dict[str, Any] = {
    "first_name": "Marko",
    "last_name": "Marković",
    "email": "marko@example.com",
    "password": "Secret123",
    "birth_date": "1994-05-17",
    "gender": "male",
    "country": "Srbija",
    "street": "Knez Mihailova",
    "street_number": "12a",
}


def test_missing_field_is_422_with_details_and_no_user_created(client: FlaskClient) -> None:
    with patch("app.auth.routes.create_user") as create_user:
        response = client.post(URL, json={key: value for key, value in BODY.items() if key != "country"})
    assert response.status_code == 422
    error = response.get_json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"] == {"country": ["Missing data for required field."]}
    create_user.assert_not_called()


def test_every_invalid_field_is_listed(client: FlaskClient) -> None:
    response = client.post(URL, json={**BODY, "email": "nope", "gender": "x", "password": "short"})
    assert response.status_code == 422
    assert set(response.get_json()["error"]["details"]) == {"email", "gender", "password"}


def test_role_in_body_is_rejected(client: FlaskClient) -> None:
    with patch("app.auth.routes.create_user") as create_user:
        response = client.post(URL, json={**BODY, "role": "admin"})
    assert response.status_code == 422
    assert set(response.get_json()["error"]["details"]) == {"role"}
    create_user.assert_not_called()


@pytest.mark.parametrize("body", [b"", b"not json", b"[]", b'"text"', b"null", b"123"])
def test_body_that_is_not_a_json_object_is_400(client: FlaskClient, body: bytes) -> None:
    response = client.post(URL, data=body, content_type="application/json")
    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "BAD_REQUEST"


def test_json_body_is_read_whatever_the_content_type_says(client: FlaskClient) -> None:
    response = client.post(URL, data=b'{"email": "nope"}', content_type="text/plain")
    assert response.status_code == 422
    assert "email" in response.get_json()["error"]["details"]


def test_deeply_nested_json_is_400_not_500(client: FlaskClient) -> None:
    response = client.post(URL, data=b"[" * 200_000, content_type="application/json")
    assert response.status_code == 400


@pytest.mark.parametrize("field", ["first_name", "street", "password"])
def test_lone_surrogate_is_422_not_500(client: FlaskClient, field: str) -> None:
    response = client.post(URL, data=json.dumps({**BODY, field: "ab1\ud800cd1"}), content_type="application/json")
    assert response.status_code == 422
    assert set(response.get_json()["error"]["details"]) == {field}


def test_logs_never_contain_the_password_or_the_email(client: FlaskClient, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        client.post(URL, json={**BODY, "gender": "x"})
    assert "Secret123" not in caplog.text
    assert "marko@example.com" not in caplog.text


def test_password_is_not_echoed_in_validation_errors(client: FlaskClient) -> None:
    response = client.post(URL, json={**BODY, "password": "short1"})
    assert response.status_code == 422
    assert "short1" not in response.get_data(as_text=True)


@pytest.mark.integration
def test_register_creates_a_hiker_with_an_argon2id_hash(users_db: Flask, integration_client: FlaskClient) -> None:
    response = integration_client.post(URL, json=BODY)
    assert response.status_code == 201
    user = response.get_json()["data"]["user"]
    assert user["role"] == "hiker"
    assert user["email"] == "marko@example.com"
    assert user["birth_date"] == "1994-05-17"
    assert user["avatar_url"] is None
    assert user["created_at"].endswith("Z")
    assert "password" not in user
    assert "password_hash" not in user
    assert "access_token" not in response.get_data(as_text=True)
    stored = db.session.execute(text("SELECT password_hash FROM users WHERE id = :id"), {"id": user["id"]}).scalar_one()
    assert stored.startswith("$argon2id$")
    assert "Secret123" not in stored


@pytest.mark.integration
def test_register_normalises_the_email(users_db: Flask, integration_client: FlaskClient) -> None:
    response = integration_client.post(URL, json={**BODY, "email": "  Marko@Example.COM "})
    assert response.status_code == 201
    assert response.get_json()["data"]["user"]["email"] == "marko@example.com"


@pytest.mark.integration
@pytest.mark.parametrize("second_email", ["marko@example.com", "MARKO@EXAMPLE.COM", " marko@example.com "])
def test_same_email_again_is_409(users_db: Flask, integration_client: FlaskClient, second_email: str) -> None:
    assert integration_client.post(URL, json=BODY).status_code == 201
    response = integration_client.post(URL, json={**BODY, "email": second_email, "first_name": "Other"})
    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == "CONFLICT"
    count = db.session.execute(text("SELECT count(*) FROM users")).scalar_one()
    assert count == 1


@pytest.mark.integration
def test_conflict_is_not_logged_with_the_email(
    users_db: Flask, integration_client: FlaskClient, caplog: pytest.LogCaptureFixture
) -> None:
    integration_client.post(URL, json=BODY)
    with caplog.at_level(logging.DEBUG):
        integration_client.post(URL, json=BODY)
    assert "marko@example.com" not in caplog.text
    assert "Secret123" not in caplog.text


@pytest.mark.integration
def test_conflict_message_does_not_leak_internals(users_db: Flask, integration_client: FlaskClient) -> None:
    integration_client.post(URL, json=BODY)
    text_body = integration_client.post(URL, json=BODY).get_data(as_text=True)
    assert "uq_users_email" not in text_body
    assert "psycopg" not in text_body
    assert "Secret123" not in text_body


@pytest.mark.integration
def test_registration_with_non_latin_text_is_stored_as_given(users_db: Flask, integration_client: FlaskClient) -> None:
    body = {**BODY, "first_name": "Жарко", "last_name": "Петровић", "street": "Кнез Михаилова"}
    response = integration_client.post(URL, json=body)
    assert response.status_code == 201
    assert response.get_json()["data"]["user"]["first_name"] == "Жарко"
