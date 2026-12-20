"""Service functions of the users module (docs/contracts/module-interfaces.md, C1)."""

import logging
from typing import Final

from sqlalchemy.exc import IntegrityError

from app.auth.passwords import hash_password
from app.auth.types import Role
from app.common.errors import Conflict
from app.extensions import db
from app.users.models import DEFAULT_ROLE, User
from app.users.schemas import NewUser

logger = logging.getLogger(__name__)

EMAIL_UNIQUE_CONSTRAINT: Final = "uq_users_email"


def create_user(new_user: NewUser, role: Role = DEFAULT_ROLE) -> User:
    """Store a new account with an argon2id password hash and return it.

    Registration always uses the default role ``hiker`` (REQ-13); only the seed passes another role.

    Raises:
        Conflict: the email is already registered (also when two requests race: the unique index decides).
    """
    user = User(
        first_name=new_user.first_name,
        last_name=new_user.last_name,
        email=new_user.email,
        password_hash=hash_password(new_user.password),
        birth_date=new_user.birth_date,
        gender=new_user.gender,
        country=new_user.country,
        street=new_user.street,
        street_number=new_user.street_number,
        role=role,
    )
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        if violated_constraint(error) != EMAIL_UNIQUE_CONSTRAINT:
            raise
        # Neither the email nor the database message goes to the log (personal data, CLAUDE.md §7).
        logger.info("Registration refused: email already registered")
        raise Conflict("This email is already registered.") from None
    return user


def get_user_by_email(email: str) -> User | None:
    """The user with this (already lower-cased) email, or ``None``."""
    user: User | None = db.session.scalar(db.select(User).where(User.email == email))
    return user


def get_user(user_id: int) -> User | None:
    """The user with this id, or ``None``."""
    user: User | None = db.session.get(User, user_id)
    return user


def violated_constraint(error: IntegrityError) -> str | None:
    """Name of the database constraint an ``IntegrityError`` broke, or ``None`` when the driver does not say."""
    diagnostics = getattr(error.orig, "diag", None)
    name = getattr(diagnostics, "constraint_name", None)
    return name if isinstance(name, str) else None
