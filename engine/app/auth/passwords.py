"""Password hashing with argon2id (REQ-70). The plain password is never stored, returned or logged."""

from typing import Final

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

# argon2-cffi defaults to argon2id with the RFC 9106 low-memory parameters.
_HASHER: Final = PasswordHasher()


def hash_password(password: str) -> str:
    """The argon2id hash of ``password`` (``$argon2id$...``), with a fresh random salt."""
    return _HASHER.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """``True`` when ``password`` matches ``password_hash``; a wrong password or an unreadable hash gives ``False``."""
    try:
        return _HASHER.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    """``True`` when the hash was made with weaker parameters than the current ones (re-hash after a good login)."""
    try:
        return _HASHER.check_needs_rehash(password_hash)
    except InvalidHashError:
        return False
