"""Demo accounts for Iteration 1 (REQ-76): one admin, one author, one hiker. Called by ``scripts/seed.py`` (C4).

Passwords and emails come from the environment, never from code. Running the seed again changes nothing: an account
whose email already exists is left as it is.
"""

import os
from collections.abc import Mapping
from datetime import date
from typing import Final

from app.auth.types import Role
from app.common.errors import Conflict
from app.users.schemas import NewUser
from app.users.services import create_user, get_user_by_email

# role -> (email variable, password variable, first name, last name)
SEED_ACCOUNTS: Final[Mapping[Role, tuple[str, str, str, str]]] = {
    "admin": ("SEED_ADMIN_EMAIL", "SEED_ADMIN_PASSWORD", "Admin", "Adminović"),
    "author": ("SEED_AUTHOR_EMAIL", "SEED_AUTHOR_PASSWORD", "Autor", "Autorović"),
    "hiker": ("SEED_HIKER_EMAIL", "SEED_HIKER_PASSWORD", "Planinar", "Planinarović"),
}
SEED_BIRTH_DATE: Final = date(1990, 1, 1)
SEED_GENDER: Final = "other"
SEED_COUNTRY: Final = "Srbija"
SEED_STREET: Final = "Knez Mihailova"
SEED_STREET_NUMBER: Final = "1"


class SeedConfigError(RuntimeError):
    """A seed email or password variable is missing."""


def seed(env: Mapping[str, str] | None = None) -> None:
    """Create the demo accounts that do not exist yet.

    Raises:
        SeedConfigError: listing every missing variable; nothing is created in that case.
    """
    source = os.environ if env is None else env
    missing = [name for pair in SEED_ACCOUNTS.values() for name in pair[:2] if not source.get(name, "").strip()]
    if missing:
        raise SeedConfigError("Missing seed variables: " + ", ".join(missing))
    for role, (email_variable, password_variable, first_name, last_name) in SEED_ACCOUNTS.items():
        email = source[email_variable].strip().lower()
        if get_user_by_email(email) is not None:
            continue
        try:
            create_user(
                NewUser(
                    first_name=first_name,
                    last_name=last_name,
                    email=email,
                    password=source[password_variable],
                    birth_date=SEED_BIRTH_DATE,
                    gender=SEED_GENDER,
                    country=SEED_COUNTRY,
                    street=SEED_STREET,
                    street_number=SEED_STREET_NUMBER,
                ),
                role,
            )
        except Conflict:
            continue  # a parallel seed run created it first
