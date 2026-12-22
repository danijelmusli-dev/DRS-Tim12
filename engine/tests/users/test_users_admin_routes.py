"""Admin: list users (REQ-15) and delete accounts (REQ-16)."""

import io
from collections.abc import Callable
from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app.common.errors import Forbidden
from app.extensions import db
from app.uploads.models import Image
from app.users import admin as admin_service
from app.users.models import RoleRequest, User
from tests.auth.conftest import make_user  # noqa: F401
from tests.c1_fixtures import users_db  # noqa: F401
from tests.uploads.conftest import PNG
from tests.users.admin_helpers import (
    ADMIN_EMAIL,
    HIKER_EMAIL,
    Account,
    SideEffects,
    account_factory,
    committed_scalar,
    error_code,
)

pytestmark = pytest.mark.integration

USERS_URL = "/api/users"
ME_URL = "/api/auth/me"


@pytest.fixture
def client(users_db: Flask) -> FlaskClient:  # noqa: F811
    return users_db.test_client()


@pytest.fixture
def account(client: FlaskClient, make_user: Callable[..., User]) -> Callable[..., Account]:  # noqa: F811
    return account_factory(client, make_user)


@pytest.fixture
def admin(account: Callable[..., Account]) -> Account:
    return account(ADMIN_EMAIL, "admin")


@pytest.fixture
def hiker(account: Callable[..., Account]) -> Account:
    return account(HIKER_EMAIL, "hiker")


def _rename(user_id: int, first_name: str, last_name: str) -> None:
    db.session.execute(db.update(User).where(User.id == user_id).values(first_name=first_name, last_name=last_name))
    db.session.commit()


def _listed(client: FlaskClient, admin: Account, query: str = "") -> list[int]:
    response = client.get(f"{USERS_URL}?{query}", headers=admin.headers)
    assert response.status_code == 200, response.get_json()
    return [user["id"] for user in response.get_json()["data"]]


def _exists(user_id: int) -> bool:
    db.session.expire_all()
    return db.session.get(User, user_id) is not None


def _delete(client: FlaskClient, admin: Account, user_id: int | str) -> Any:
    return client.delete(f"{USERS_URL}/{user_id}", headers=admin.headers)


# ----- GET /users -----


def test_only_admins_list_users(client: FlaskClient, hiker: Account, account: Callable[..., Account]) -> None:
    assert client.get(USERS_URL).status_code == 401
    for who in (hiker, account("author@example.com", "author")):
        response = client.get(USERS_URL, headers=who.headers)
        assert (response.status_code, error_code(response)) == (403, "FORBIDDEN")


def test_lists_every_user_newest_first_without_the_password(
    client: FlaskClient, admin: Account, hiker: Account
) -> None:
    response = client.get(USERS_URL, headers=admin.headers)
    body = response.get_json()
    assert [user["id"] for user in body["data"]] == [hiker.id, admin.id]
    assert body["meta"] == {"page": 1, "per_page": 20, "total": 2, "pages": 1}
    assert "password_hash" not in body["data"][0]
    assert body["data"][0]["email"] == HIKER_EMAIL
    assert response.headers["Cache-Control"] == "no-store"


def test_filter_by_role(client: FlaskClient, admin: Account, hiker: Account, account: Callable[..., Account]) -> None:
    author = account("author@example.com", "author")
    assert _listed(client, admin, "role=author") == [author.id]
    assert _listed(client, admin, "role=hiker") == [hiker.id]
    assert _listed(client, admin, "role=admin") == [admin.id]


def test_search_in_names_and_email_ignores_case(
    client: FlaskClient, admin: Account, account: Callable[..., Account]
) -> None:
    ana = account("ana@example.com", "hiker")
    _rename(ana.id, "Ana", "Petrović")
    jovan = account("jovan@mail.rs", "hiker")
    _rename(jovan.id, "Jovan", "Anić")
    assert _listed(client, admin, "q=ANA") == [ana.id]
    assert _listed(client, admin, "q=petro") == [ana.id]
    assert set(_listed(client, admin, "q=an")) == {ana.id, jovan.id}
    assert _listed(client, admin, "q=mail.rs") == [jovan.id]
    assert len(_listed(client, admin, "q=%20%20")) == 3  # a blank search is no filter


def test_search_wildcards_are_literal(client: FlaskClient, admin: Account, account: Callable[..., Account]) -> None:
    percent = account("percent@example.com", "hiker")
    _rename(percent.id, "100%", "Sure")
    assert _listed(client, admin, "q=%25") == [percent.id]
    assert _listed(client, admin, "q=_") == []


def test_sort_by_last_name_and_ties_by_id(client: FlaskClient, admin: Account, account: Callable[..., Account]) -> None:
    _rename(admin.id, "Admin", "Zec")
    first = account("b1@example.com", "hiker")
    second = account("b2@example.com", "hiker")
    for user in (first, second):
        _rename(user.id, "Isti", "Babić")
    assert _listed(client, admin, "sort=last_name") == [first.id, second.id, admin.id]
    assert _listed(client, admin, "sort=-last_name") == [admin.id, second.id, first.id]
    assert _listed(client, admin, "sort=created_at") == [admin.id, first.id, second.id]


def test_pagination(client: FlaskClient, admin: Account, account: Callable[..., Account]) -> None:
    for n in range(2):
        account(f"u{n}@example.com", "hiker")
    body = client.get(f"{USERS_URL}?page=2&per_page=2", headers=admin.headers).get_json()
    assert [user["id"] for user in body["data"]] == [admin.id]  # newest first: the admin was created first
    assert body["meta"] == {"page": 2, "per_page": 2, "total": 3, "pages": 2}


@pytest.mark.parametrize(
    "query", ["role=guest", "role=", "sort=email", "sort=-password_hash", "page=x", "per_page=0", f"q={'a' * 101}"]
)
def test_invalid_query_is_422(client: FlaskClient, admin: Account, query: str) -> None:
    response = client.get(f"{USERS_URL}?{query}", headers=admin.headers)
    assert (response.status_code, error_code(response)) == (422, "VALIDATION_ERROR")


# ----- DELETE /users/{id} -----


def test_only_admins_delete(client: FlaskClient, hiker: Account, account: Callable[..., Account]) -> None:
    other = account("other@example.com", "hiker")
    assert client.delete(f"{USERS_URL}/{other.id}").status_code == 401
    assert _delete(client, hiker, other.id).status_code == 403
    assert _exists(other.id)


def test_admin_deletes_an_account(
    client: FlaskClient, admin: Account, hiker: Account, side_effects: SideEffects
) -> None:
    def committed_before_call(*_args: Any) -> None:
        assert committed_scalar(db.select(User.id).where(User.id == hiker.id)) is None

    side_effects.invalidate_caches.side_effect = committed_before_call
    side_effects.disconnect_user.side_effect = committed_before_call
    response = _delete(client, admin, hiker.id)
    assert (response.status_code, response.data) == (204, b"")
    assert not _exists(hiker.id)
    side_effects.invalidate_caches.assert_called_once_with()
    side_effects.disconnect_user.assert_called_once_with(hiker.id)


def test_deleted_users_token_stops_working_at_once(
    client: FlaskClient, admin: Account, hiker: Account, side_effects: SideEffects
) -> None:
    assert client.get(ME_URL, headers=hiker.headers).status_code == 200
    _delete(client, admin, hiker.id)
    assert client.get(ME_URL, headers=hiker.headers).status_code == 401


def test_delete_takes_requests_and_images_with_it(
    client: FlaskClient, admin: Account, hiker: Account, side_effects: SideEffects
) -> None:
    assert client.post("/api/users/me/author-request", headers=hiker.headers).status_code == 201
    upload = client.put(
        "/api/users/me/avatar",
        data={"image": (io.BytesIO(PNG), "me.png")},
        content_type="multipart/form-data",
        headers=hiker.headers,
    )
    assert upload.status_code == 200
    _delete(client, admin, hiker.id)
    db.session.expire_all()
    assert db.session.scalar(db.select(db.func.count()).select_from(RoleRequest)) == 0
    assert db.session.scalar(db.select(db.func.count()).select_from(Image)) == 0


def test_deleting_the_reviewer_keeps_the_decision(
    client: FlaskClient, admin: Account, hiker: Account, account: Callable[..., Account], side_effects: SideEffects
) -> None:
    request_id = client.post("/api/users/me/author-request", headers=hiker.headers).get_json()["data"]["request"]["id"]
    client.post(f"/api/admin/role-requests/{request_id}/approve", headers=admin.headers)
    other_admin = account("second-admin@example.com", "admin")
    assert _delete(client, other_admin, admin.id).status_code == 204
    db.session.expire_all()
    request = db.session.get(RoleRequest, request_id)
    assert request is not None
    assert (request.status, request.reviewed_by) == ("approved", None)


def test_admin_cannot_delete_themselves(client: FlaskClient, admin: Account, side_effects: SideEffects) -> None:
    response = _delete(client, admin, admin.id)
    assert (response.status_code, error_code(response)) == (403, "FORBIDDEN")
    assert _exists(admin.id)
    side_effects.invalidate_caches.assert_not_called()
    side_effects.disconnect_user.assert_not_called()


def test_admin_can_delete_another_admin(
    client: FlaskClient, admin: Account, account: Callable[..., Account], side_effects: SideEffects
) -> None:
    other_admin = account("second-admin@example.com", "admin")
    assert _delete(client, admin, other_admin.id).status_code == 204
    assert not _exists(other_admin.id)


@pytest.mark.parametrize("user_id", ["999", "2147483647"])
def test_unknown_user_is_404(client: FlaskClient, admin: Account, side_effects: SideEffects, user_id: str) -> None:
    response = _delete(client, admin, user_id)
    assert (response.status_code, error_code(response)) == (404, "NOT_FOUND")
    side_effects.invalidate_caches.assert_not_called()


@pytest.mark.parametrize("user_id", ["0", "-1", "2147483648", "abc"])
def test_invalid_user_id_is_404(client: FlaskClient, admin: Account, user_id: str) -> None:
    assert _delete(client, admin, user_id).status_code == 404


# ----- last admin (service level: the API cannot reach it one request at a time) -----


def test_admin_who_was_deleted_meanwhile_cannot_delete_the_last_admin(
    users_db: Flask,  # noqa: F811
    make_user: Callable[..., User],  # noqa: F811
    side_effects: SideEffects,
) -> None:
    # The second of two admins deleting each other runs after the first committed: its own account is gone and the
    # only admin left is its target. The concurrent case is in test_users_admin_locking.py.
    first = make_user(email="a1@example.com", role="admin")
    second = make_user(email="a2@example.com", role="admin")
    first_id, second_id = first.id, second.id
    admin_service.delete_user(second_id, actor_id=first_id)
    with pytest.raises(Forbidden):
        admin_service.delete_user(first_id, actor_id=second_id)
    assert _exists(first_id)


def test_caller_who_is_no_longer_an_admin_cannot_delete(
    users_db: Flask,  # noqa: F811
    make_user: Callable[..., User],  # noqa: F811
    side_effects: SideEffects,
) -> None:
    demoted = make_user(email="was-admin@example.com", role="hiker")
    target = make_user(email="target@example.com", role="hiker")
    target_id = target.id
    with pytest.raises(Forbidden):
        admin_service.delete_user(target_id, actor_id=demoted.id)
    db.session.rollback()
    assert _exists(target_id)
