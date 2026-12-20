"""Shared types of the auth module (docs/contracts/module-interfaces.md, C1)."""

from dataclasses import dataclass
from typing import Final, Literal, get_args

Role = Literal["hiker", "author", "admin"]

ROLES: Final[tuple[str, ...]] = get_args(Role)


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    """The user behind a request. ``role`` is read from the database on every request, never from the token."""

    id: int
    role: Role
