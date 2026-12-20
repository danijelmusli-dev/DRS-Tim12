"""Users services and seed (T-1.1)."""

from datetime import date

import pytest
from flask import Flask

from app.common.errors import Conflict
from app.extensions import db
from app.users.models import User
from app.users.schemas import NewUser
from app.users.seed import SEED_ACCOUNTS, SeedConfigError, seed
from app.users.services import create_user, get_user_by_email

NEW_USER = NewUser(
    first_name="Marko",
    last_name="Marković",
    email="marko@example.com",
    password="Secret123",
    birth_date=date(1994, 5, 17),
    gender="male",
    country="Srbija",
    street="Knez Mihailova",
    street_number="12a",
)

SEED_ENV = {
    "SEED_ADMIN_EMAIL": "Admin@Example.com",
    "SEED_ADMIN_PASSWORD": "AdminPass123",
    "SEED_AUTHOR_EMAIL": "author@example.com",
    "SEED_AUTHOR_PASSWORD": "AuthorPass123",
    "SEED_HIKER_EMAIL": "hiker@example.com",
    "SEED_HIKER_PASSWORD": "HikerPass123",
}


def count_users() -> int:
    return db.session.query(User).count()


@pytest.mark.integration
def test_create_user_defaults_to_hiker_and_hashes_the_password(users_db: Flask) -> None:
    user = create_user(NEW_USER)
    assert user.role == "hiker"
    assert user.password_hash.startswith("$argon2id$")
    assert user.created_at is not None


@pytest.mark.integration
def test_create_user_duplicate_email_raises_conflict_and_keeps_the_session_usable(users_db: Flask) -> None:
    create_user(NEW_USER)
    with pytest.raises(Conflict):
        create_user(NEW_USER)
    assert count_users() == 1
    assert get_user_by_email("marko@example.com") is not None


@pytest.mark.integration
def test_get_user_by_email(users_db: Flask) -> None:
    assert get_user_by_email("marko@example.com") is None
    create_user(NEW_USER)
    found = get_user_by_email("marko@example.com")
    assert found is not None
    assert found.first_name == "Marko"


@pytest.mark.integration
def test_seed_creates_one_account_per_role(users_db: Flask) -> None:
    seed(SEED_ENV)
    roles = {user.role: user.email for user in db.session.query(User).all()}
    assert roles == {"admin": "admin@example.com", "author": "author@example.com", "hiker": "hiker@example.com"}
    admin = get_user_by_email("admin@example.com")
    assert admin is not None
    assert admin.password_hash.startswith("$argon2id$")
    assert "AdminPass123" not in admin.password_hash


@pytest.mark.integration
def test_seed_twice_makes_no_duplicates_and_keeps_existing_accounts(users_db: Flask) -> None:
    seed(SEED_ENV)
    first_hash = get_user_by_email("admin@example.com").password_hash  # type: ignore[union-attr]
    seed({**SEED_ENV, "SEED_ADMIN_PASSWORD": "ChangedPass123"})
    assert count_users() == len(SEED_ACCOUNTS)
    assert get_user_by_email("admin@example.com").password_hash == first_hash  # type: ignore[union-attr]


def test_seed_reports_every_missing_variable_and_creates_nothing() -> None:
    env = {name: value for name, value in SEED_ENV.items() if name not in {"SEED_ADMIN_PASSWORD", "SEED_HIKER_EMAIL"}}
    with pytest.raises(SeedConfigError) as caught:
        seed(env)
    message = str(caught.value)
    assert "SEED_ADMIN_PASSWORD" in message
    assert "SEED_HIKER_EMAIL" in message
    assert "AdminPass123" not in message


def test_seed_treats_blank_variables_as_missing() -> None:
    with pytest.raises(SeedConfigError, match="SEED_AUTHOR_PASSWORD"):
        seed({**SEED_ENV, "SEED_AUTHOR_PASSWORD": "   "})
