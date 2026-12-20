"""Authentication services (docs/contracts/module-interfaces.md, C1): login, logout and token checks."""

import logging
from dataclasses import dataclass
from secrets import token_urlsafe
from typing import Final, cast

from redis.exceptions import RedisError
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from app.auth import lockout, tokens
from app.auth.passwords import hash_password, needs_rehash, verify_password
from app.auth.tokens import TokenClaims
from app.auth.types import ROLES, AuthenticatedUser, Role
from app.common.errors import ServiceUnavailable, Unauthorized
from app.extensions import db
from app.users.models import User
from app.users.services import get_user_by_email

logger = logging.getLogger(__name__)

INVALID_CREDENTIALS_MESSAGE: Final = "Invalid email or password."


@dataclass(frozen=True, slots=True)
class LoginResult:
    access_token: str
    expires_in: int
    user: User


@dataclass(frozen=True, slots=True)
class VerifiedToken:
    """A token that passed every check, with the user it belongs to (the role comes from the database)."""

    claims: TokenClaims
    user: AuthenticatedUser


# Checked for an unknown email, so the answer takes as long as for a real account (no account probing). Made once at
# import, so the first unknown-email login of a worker is not slower than the others.
_DUMMY_PASSWORD_HASH: Final = hash_password(token_urlsafe(32))


def login(email: str, password: str) -> LoginResult:
    """Check the credentials and issue an access token (REQ-08, REQ-09, REQ-10).

    The attempt is counted (and the lock checked) before the password is checked.

    Raises:
        AccountLocked: the account is locked (423), or this failure was the last one allowed.
        Unauthorized: wrong email or password, with the same message for both.
    """
    attempt = lockout.count_attempt(email)
    user = get_user_by_email(email)
    password_hash = user.password_hash if user is not None else _DUMMY_PASSWORD_HASH
    password_ok = verify_password(password_hash, password)
    if user is None or not password_ok:
        if attempt >= lockout.LOGIN_MAX_FAILURES:
            raise lockout.lock(email)
        raise Unauthorized(INVALID_CREDENTIALS_MESSAGE)
    lockout.clear_failures(email)
    _upgrade_password_hash(user, password)
    issued = tokens.issue_access_token(user.id)
    return LoginResult(access_token=issued.value, expires_in=issued.expires_in, user=user)


def _upgrade_password_hash(user: User, password: str) -> None:
    """Store a fresh hash when the stored one uses weaker parameters; a failure here must not fail the login."""
    if not needs_rehash(user.password_hash):
        return
    new_hash = hash_password(password)
    try:
        # Only if the hash is still the one that was verified: a password changed meanwhile must not be reverted.
        db.session.execute(
            db.update(User)
            .where(User.id == user.id, User.password_hash == user.password_hash)
            .values(password_hash=new_hash)
        )
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        logger.warning("Could not store the upgraded password hash", exc_info=True)


def _verify(token: str) -> VerifiedToken:
    claims = tokens.decode_access_token(token)
    if tokens.is_revoked(claims.jti):
        logger.info("Access token rejected: logged out")
        raise Unauthorized
    role = db.session.scalar(db.select(User.role).where(User.id == claims.user_id))
    if role is None or role not in ROLES:
        logger.info("Access token rejected: unknown user")
        raise Unauthorized
    return VerifiedToken(claims=claims, user=AuthenticatedUser(id=claims.user_id, role=cast(Role, role)))


def authenticate_token() -> VerifiedToken:
    """Verify the ``Authorization: Bearer`` token of the current request.

    Raises:
        Unauthorized: missing, malformed, expired or logged-out token, or the user no longer exists.
    Redis and database errors propagate and the API answers 503 (fail closed).
    """
    token = tokens.bearer_token_from_request()
    if token is None:
        raise Unauthorized
    return _verify(token)


def authenticate_request() -> AuthenticatedUser:
    """Authenticate the current request (used by ``@login_required`` and ``@role_required``).

    Raises:
        Unauthorized: any token problem or an unknown user.
        redis.exceptions.RedisError / sqlalchemy.exc.OperationalError: a service is down; mapped to 503.
    """
    return authenticate_token().user


def verify_socket_token(token: str | None) -> AuthenticatedUser | None:
    """Same checks as ``authenticate_request`` for the Socket.IO handshake; ``None`` means refuse the connection.

    Raises:
        ServiceUnavailable: Redis or the database is down (the caller refuses the connection too).
    """
    if not isinstance(token, str) or not token:
        return None
    try:
        return _verify(token).user
    except Unauthorized:
        return None
    except (RedisError, OperationalError):
        logger.error("Socket token check failed: Redis or the database is unavailable", exc_info=True)
        raise ServiceUnavailable from None


def logout(verified: VerifiedToken) -> None:
    """Blacklist the token until it would expire anyway (REQ-11). Logging out twice is harmless."""
    tokens.revoke(verified.claims)
