"""Demo accounts for Iteration 1 (REQ-76): one admin, one author, one hiker. Called by ``scripts/seed.py`` (C4).

Passwords and emails come from the environment, never from code, and pass the same validation as registration. Running
the seed again changes nothing: an account whose email already exists with the intended role is left as it is.
"""

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

from marshmallow import ValidationError

from app.auth.types import Role
from app.common.errors import Conflict
from app.users.schemas import NewUser, RegistrationSchema
from app.users.services import create_user, get_user_by_email

logger = logging.getLogger(__name__)

# role -> (email variable, password variable, first name, last name)
SEED_ACCOUNTS: Final[Mapping[Role, tuple[str, str, str, str]]] = {
    "admin": ("SEED_ADMIN_EMAIL", "SEED_ADMIN_PASSWORD", "Admin", "Adminović"),
    "author": ("SEED_AUTHOR_EMAIL", "SEED_AUTHOR_PASSWORD", "Autor", "Autorović"),
    "hiker": ("SEED_HIKER_EMAIL", "SEED_HIKER_PASSWORD", "Planinar", "Planinarović"),
}
SEED_PROFILE: Final[Mapping[str, str]] = {
    "birth_date": "1990-01-01",
    "gender": "other",
    "country": "Srbija",
    "street": "Knez Mihailova",
    "street_number": "1",
}


class SeedConfigError(RuntimeError):
    """The seed variables are missing or invalid. The message names variables and fields, never their values."""


@dataclass(frozen=True, slots=True)
class _Account:
    role: Role
    new_user: NewUser


def seed(env: Mapping[str, str] | None = None) -> None:
    """Create the demo accounts that do not exist yet.

    Raises:
        SeedConfigError: a variable is missing or invalid, two roles share one email, or an email already belongs to
            an account with another role. Nothing is created in that case.
    """
    source = os.environ if env is None else env
    accounts = _read_accounts(source)
    _check_distinct_emails(accounts)
    pending = [account for account in accounts if _needs_creating(account)]
    for account in pending:
        try:
            create_user(account.new_user, account.role)
        except Conflict:
            logger.info("Seed: the %s account was created by a parallel run", account.role)


def _read_accounts(source: Mapping[str, str]) -> list[_Account]:
    missing = [name for pair in SEED_ACCOUNTS.values() for name in pair[:2] if not source.get(name, "").strip()]
    if missing:
        raise SeedConfigError("Missing seed variables: " + ", ".join(missing))
    accounts: list[_Account] = []
    problems: list[str] = []
    for role, (email_variable, password_variable, first_name, last_name) in SEED_ACCOUNTS.items():
        data: dict[str, Any] = {
            **SEED_PROFILE,
            "first_name": first_name,
            "last_name": last_name,
            "email": source[email_variable],
            "password": source[password_variable],
        }
        try:
            accounts.append(_Account(role, RegistrationSchema().load(data)))
        except ValidationError as error:
            fields = {"email": email_variable, "password": password_variable}
            problems.extend(fields.get(str(field), str(field)) for field in error.messages_dict)
    if problems:
        raise SeedConfigError("Invalid seed variables: " + ", ".join(problems))
    return accounts


def _check_distinct_emails(accounts: list[_Account]) -> None:
    emails = [account.new_user.email for account in accounts]
    if len(set(emails)) != len(emails):
        raise SeedConfigError("Seed emails must be different for every role")


def _needs_creating(account: _Account) -> bool:
    existing = get_user_by_email(account.new_user.email)
    if existing is None:
        return True
    if existing.role != account.role:
        # e.g. the admin email was registered as a hiker first; a silent skip would leave the system without an admin
        raise SeedConfigError(f"The {account.role} seed email already belongs to a {existing.role} account")
    return False
