"""Fixtures for the users tests."""

from collections.abc import Iterator
from unittest.mock import patch

import pytest

from tests.c1_fixtures import users_db  # noqa: F401
from tests.users.admin_helpers import SideEffects


@pytest.fixture
def side_effects() -> Iterator[SideEffects]:
    """Patched where the users module looks them up, so no test waits for Redis or sends anything."""
    with (
        patch("app.users.role_requests.emit_to_admins") as to_admins,
        patch("app.users.role_requests.emit_to_user") as to_user,
        patch("app.users.role_requests.enqueue_role_decision_email") as email,
        patch("app.users.admin.invalidate_trail_caches") as caches,
        patch("app.users.admin.disconnect_user") as disconnect,
    ):
        yield SideEffects(to_admins, to_user, email, caches, disconnect)
