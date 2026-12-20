"""Users services and seed (T-1.1)."""

from dataclasses import replace
from datetime import date

import pytest
from flask import Flask

from app.auth.passwords import verify_password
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
    assert verify_password(admin.password_hash, "AdminPass123")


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


@pytest.mark.parametrize(
    ("variable", "value"),
    [("SEED_ADMIN_EMAIL", "not-an-email"), ("SEED_ADMIN_PASSWORD", "weak")],
)
def test_seed_validates_like_registration_and_names_the_variable_not_the_value(variable: str, value: str) -> None:
    with pytest.raises(SeedConfigError) as caught:
        seed({**SEED_ENV, variable: value})
    assert variable in str(caught.value)
    assert value not in str(caught.value)


def test_seed_rejects_one_email_for_two_roles() -> None:
    with pytest.raises(SeedConfigError, match="different"):
        seed({**SEED_ENV, "SEED_AUTHOR_EMAIL": "ADMIN@example.com"})


@pytest.mark.integration
def test_seed_refuses_when_an_email_belongs_to_another_role_and_creates_nothing(users_db: Flask) -> None:
    create_user(replace(NEW_USER, email="admin@example.com"))  # registered as a hiker first
    with pytest.raises(SeedConfigError, match="admin seed email already belongs to a hiker"):
        seed(SEED_ENV)
    assert count_users() == 1


@pytest.mark.integration
def test_seed_survives_a_parallel_run_creating_an_account_first(
    users_db: Flask, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_create_user = create_user

    def racing_create_user(new_user: NewUser, role: str) -> User:
        real_create_user(new_user, role)  # type: ignore[arg-type]  # the "other run" wins
        return real_create_user(new_user, role)  # type: ignore[arg-type]  # then ours collides

    monkeypatch.setattr("app.users.seed.create_user", racing_create_user)
    seed(SEED_ENV)
    assert count_users() == len(SEED_ACCOUNTS)


@pytest.mark.integration
def test_create_user_reraises_other_integrity_errors(users_db: Flask) -> None:
    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError):
        create_user(NEW_USER, "superuser")  # type: ignore[arg-type]  # violates ck_users_role
    assert count_users() == 0
