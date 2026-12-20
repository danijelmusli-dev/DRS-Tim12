"""Fixtures for the auth tests."""

from collections.abc import Callable
from datetime import date

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app.auth.types import Role
from app.users.models import User
from app.users.schemas import NewUser
from app.users.services import create_user
from tests.c1_fixtures import users_db  # noqa: F401

PASSWORD = "Secret123"
EMAIL = "marko@example.com"
LOGIN_URL = "/api/auth/login"


@pytest.fixture
def make_user(users_db: Flask) -> Callable[..., User]:  # noqa: F811
    """Create an account directly in the database (needs ``users_db``)."""

    def make(email: str = EMAIL, role: Role = "hiker", password: str = PASSWORD) -> User:
        new_user = NewUser(
            first_name="Marko",
            last_name="Marković",
            email=email,
            password=password,
            birth_date=date(1994, 5, 17),
            gender="male",
            country="Srbija",
            street="Knez Mihailova",
            street_number="12a",
        )
        return create_user(new_user, role)

    return make


def log_in(client: FlaskClient, email: str = EMAIL, password: str = PASSWORD) -> str:
    """Log in through the API and return the access token."""
    response = client.post(LOGIN_URL, json={"email": email, "password": password})
    assert response.status_code == 200, response.get_json()
    token: str = response.get_json()["data"]["access_token"]
    return token


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
