"""``@login_required``, ``@role_required`` and ``get_current_user`` (docs/contracts/module-interfaces.md, C1).

The decorators are final. Only ``authenticate_request`` (``app.auth.services``) is a stub until T-1.2.
"""

from collections.abc import Callable
from functools import wraps
from typing import Final

from flask import g

from app.auth.services import authenticate_request
from app.auth.types import ROLES, AuthenticatedUser, Role
from app.common.errors import Forbidden

_CURRENT_USER_KEY: Final = "current_user"


def login_required[**P, R](view: Callable[P, R]) -> Callable[P, R]:
    """Allow the request only with a valid access token of an existing user."""

    @wraps(view)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        setattr(g, _CURRENT_USER_KEY, authenticate_request())
        return view(*args, **kwargs)

    return wrapper


def role_required[**P, R](*roles: Role) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Like ``login_required``, and the role read from the database must be one of ``roles``."""
    if not roles:
        raise ValueError("role_required needs at least one role")
    unknown = {role for role in roles if role not in ROLES}
    if unknown:  # a typo or a bare ``@role_required`` would otherwise mean a permanent 403 or a lost view
        raise ValueError(f"role_required got unknown roles: {sorted(map(str, unknown))}")
    allowed = frozenset(roles)

    def decorator(view: Callable[P, R]) -> Callable[P, R]:
        @wraps(view)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            user = authenticate_request()
            if user.role not in allowed:
                raise Forbidden
            setattr(g, _CURRENT_USER_KEY, user)
            return view(*args, **kwargs)

        return wrapper

    return decorator


def get_current_user() -> AuthenticatedUser:
    """The user authenticated for this request; only valid inside a view decorated with the decorators above."""
    user: AuthenticatedUser | None = getattr(g, _CURRENT_USER_KEY, None)
    if user is None:
        raise RuntimeError("get_current_user() called outside a @login_required / @role_required view")
    return user
