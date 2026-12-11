"""Stand-in for C1's ``verify_socket_token`` (expected, owner confirms). Spike only: fixed tokens, no JWT.

A token maps to (user id, role, jti). The blacklist check is real: Redis key ``auth:blacklist:{jti}`` (C1's key pattern).
"""

from __future__ import annotations

from dataclasses import dataclass

import redis


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    id: int
    role: str
    jti: str


SPIKE_TOKENS: dict[str, AuthenticatedUser] = {
    "alice-token": AuthenticatedUser(id=1, role="hiker", jti="jti-alice"),
    "bob-token": AuthenticatedUser(id=2, role="hiker", jti="jti-bob"),
    "admin-token": AuthenticatedUser(id=3, role="admin", jti="jti-admin"),
    "carol-token": AuthenticatedUser(id=4, role="author", jti="jti-carol"),
}


def blacklist_key(jti: str) -> str:
    return f"auth:blacklist:{jti}"


def verify_socket_token(token: object, redis_client: redis.Redis) -> AuthenticatedUser | None:
    """Return the user for a valid, non-blacklisted token, else ``None``. Redis errors propagate (fail-closed)."""
    if not isinstance(token, str):
        return None
    user = SPIKE_TOKENS.get(token)
    if user is None or redis_client.exists(blacklist_key(user.jti)):
        return None
    return user
