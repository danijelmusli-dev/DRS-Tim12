"""Shared types of the auth module (docs/contracts/module-interfaces.md, C1)."""

from dataclasses import dataclass
from typing import Final, Literal, get_args

Role = Literal["hiker", "author", "admin"]

ROLES: Final[tuple[str, ...]] = get_args(Role)
HIKER_ROLE: Final = "hiker"
AUTHOR_ROLE: Final = "author"
ADMIN_ROLE: Final = "admin"


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """The user behind a request. ``role`` is read from the database on every request, never from the token."""

    id: int
    role: Role
