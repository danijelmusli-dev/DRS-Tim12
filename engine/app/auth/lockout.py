"""Failed-login counter and account lock in Redis (REQ-10, docs/contracts/redis-keys.md).

The counter is raised before the password is checked, in one atomic Lua script that also sets its TTL, so parallel
requests cannot all slip past the limit and a counter never exists without a TTL. Redis errors are not caught here:
login fails closed (``503``, see ``app.common.errors``).
"""

import hashlib
import hmac
from typing import Final

from flask import current_app

from app.common.errors import AccountLocked
from app.infra.redis import get_redis

LOGIN_MAX_FAILURES: Final = 3
LOGIN_LOCK_SECONDS: Final = 15 * 60

_FAILS_KEY: Final = "auth:login:fails:{}"
_LOCK_KEY: Final = "auth:login:lock:{}"
_HASH_KEY_LABEL: Final = b"drs-auth-login-email-hash"

# KEYS: fails, lock. ARGV: ttl, max failures. Returns -2 when the account is already locked, the new count, or -1 when
# this attempt is over the limit (parallel requests that started before the lock was set); then the lock is set here.
# The lock check and the count are one step, so no request can slip between them.
_COUNT_ATTEMPT_SCRIPT: Final = """
if redis.call('EXISTS', KEYS[2]) == 1 then
  return -2
end
local attempts = redis.call('INCR', KEYS[1])
if attempts == 1 or redis.call('TTL', KEYS[1]) < 0 then
  redis.call('EXPIRE', KEYS[1], ARGV[1])
end
if attempts > tonumber(ARGV[2]) then
  redis.call('SET', KEYS[2], '1', 'EX', ARGV[1])
  redis.call('DEL', KEYS[1])
  return -1
end
return attempts
"""
_OVER_LIMIT: Final = -1
_ALREADY_LOCKED: Final = -2


def email_hash(email: str) -> str:
    """Hex HMAC-SHA256 of the normalised email, so Redis key names do not show emails or match a list of known ones."""
    secret = current_app.config["JWT_SECRET_KEY"].encode()
    key = hmac.new(secret, _HASH_KEY_LABEL, hashlib.sha256).digest()
    # Normalised here too, so a caller that forgets cannot get a second counter by changing letter case.
    return hmac.new(key, email.strip().lower().encode(), hashlib.sha256).hexdigest()


def _locked(retry_after_seconds: int) -> AccountLocked:
    return AccountLocked(extra={"retry_after_seconds": retry_after_seconds})


def count_attempt(email: str) -> int:
    """Count one login attempt before the password is checked and return the attempt number (1 to the limit).

    Raises:
        AccountLocked: the account is locked (even a correct password is refused), or more attempts than the limit
            were already in flight and the lock is set now.
    """
    digest = email_hash(email)
    fails_key = _FAILS_KEY.format(digest)
    lock_key = _LOCK_KEY.format(digest)
    attempts = get_redis().eval(_COUNT_ATTEMPT_SCRIPT, 2, fails_key, lock_key, LOGIN_LOCK_SECONDS, LOGIN_MAX_FAILURES)
    if attempts == _ALREADY_LOCKED:
        remaining = get_redis().ttl(lock_key)
        raise _locked(remaining if remaining > 0 else LOGIN_LOCK_SECONDS)
    if attempts == _OVER_LIMIT:
        raise _locked(LOGIN_LOCK_SECONDS)
    return int(attempts)


def lock(email: str) -> AccountLocked:
    """Lock the account for ``LOGIN_LOCK_SECONDS``, drop its counter and return the error to raise."""
    digest = email_hash(email)
    pipeline = get_redis().pipeline()
    pipeline.set(_LOCK_KEY.format(digest), "1", ex=LOGIN_LOCK_SECONDS)
    pipeline.delete(_FAILS_KEY.format(digest))
    pipeline.execute()
    return _locked(LOGIN_LOCK_SECONDS)


def clear_failures(email: str) -> None:
    """Forget the failed attempts after a successful login."""
    get_redis().delete(_FAILS_KEY.format(email_hash(email)))
