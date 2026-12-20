"""Access tokens (JWT) and the logout blacklist (REQ-08, REQ-11, docs/contracts/redis-keys.md).

The token carries only the user id (``sub``) and ``jti``; the role is read from the database on every request.
"""

import logging
import time
from dataclasses import dataclass
from typing import Any, Final

from flask import current_app, request
from flask_jwt_extended import create_access_token, decode_token
from flask_jwt_extended.exceptions import JWTExtendedException
from jwt import PyJWTError

from app.common.errors import Unauthorized
from app.infra.redis import get_redis

logger = logging.getLogger(__name__)

_BLACKLIST_KEY: Final = "auth:blacklist:{}"
_BEARER_SCHEME: Final = "bearer"
_TYPE_CLAIM_ACCESS: Final = "access"
MAX_USER_ID_DIGITS: Final = 18  # fits a signed 64-bit integer


class _BadClaimsError(Exception):
    """A signature-checked token whose claims are not what this API issues."""


@dataclass(frozen=True, slots=True)
class IssuedToken:
    value: str
    expires_in: int


@dataclass(frozen=True, slots=True)
class TokenClaims:
    user_id: int
    jti: str
    expires_at: int


def issue_access_token(user_id: int) -> IssuedToken:
    """A signed access token for ``user_id`` and its lifetime in seconds (``JWT_ACCESS_TOKEN_EXPIRES``)."""
    value: str = create_access_token(identity=str(user_id))
    return IssuedToken(value=value, expires_in=int(current_app.config["JWT_ACCESS_TOKEN_EXPIRES"]))


def bearer_token_from_request() -> str | None:
    """The token of ``Authorization: Bearer <token>``, or ``None`` when the header is missing or has another shape."""
    parts = request.headers.get("Authorization", "").split()
    if len(parts) == 2 and parts[0].lower() == _BEARER_SCHEME:
        return parts[1]
    return None


def _claims_of(decoded: dict[str, Any]) -> TokenClaims:
    """The claims of a signature-checked token; ``_BadClaimsError`` when one is missing or has an unexpected shape."""
    subject = decoded.get("sub")
    jti = decoded.get("jti")
    expires_at = decoded.get("exp")
    if decoded.get("type") != _TYPE_CLAIM_ACCESS:
        raise _BadClaimsError("not an access token")
    if not (
        isinstance(subject, str) and subject.isascii() and subject.isdigit() and len(subject) <= MAX_USER_ID_DIGITS
    ):
        raise _BadClaimsError("subject is not a user id")
    if not isinstance(jti, str) or not isinstance(expires_at, int):
        raise _BadClaimsError("unexpected claim shape")
    return TokenClaims(user_id=int(subject), jti=jti, expires_at=expires_at)


def decode_access_token(token: str) -> TokenClaims:
    """Check signature, expiry and type of ``token``.

    Raises:
        Unauthorized: the token is malformed, forged, expired or not an access token. The reason is only logged.
    """
    try:
        return _claims_of(decode_token(token))
    except (JWTExtendedException, PyJWTError, _BadClaimsError) as error:
        logger.info("Access token rejected: %s", type(error).__name__)
        raise Unauthorized from None


def is_revoked(jti: str) -> bool:
    """``True`` when the token was logged out. Raises the Redis error when Redis is down (fail closed)."""
    return bool(get_redis().exists(_BLACKLIST_KEY.format(jti)))


def revoke(claims: TokenClaims) -> None:
    """Blacklist the token until its own expiry, so the key needs no cleanup."""
    remaining = max(claims.expires_at - int(time.time()), 1)
    get_redis().set(_BLACKLIST_KEY.format(claims.jti), "1", ex=remaining)
