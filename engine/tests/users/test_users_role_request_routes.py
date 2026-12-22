"""Author requests: ask (REQ-14), list and decide as admin (REQ-17), live events (REQ-19)."""

import re
from collections.abc import Callable
from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app.extensions import db
from app.realtime.events import ServerEvent
from app.users.models import RoleRequest, User
from tests.auth.conftest import make_user  # noqa: F401
from tests.c1_fixtures import users_db  # noqa: F401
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

MY_URL = "/api/users/me/author-request"
ADMIN_URL = "/api/admin/role-requests"
ME_URL = "/api/auth/me"
TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


@pytest.fixture
def client(users_db: Flask) -> FlaskClient:  # noqa: F811
    return users_db.test_client()


@pytest.fixture
def account(client: FlaskClient, make_user: Callable[..., User]) -> Callable[..., Account]:  # noqa: F811
    return account_factory(client, make_user)


@pytest.fixture
def hiker(account: Callable[..., Account]) -> Account:
    return account(HIKER_EMAIL, "hiker")


@pytest.fixture
def admin(account: Callable[..., Account]) -> Account:
    return account(ADMIN_EMAIL, "admin")


def _ask(client: FlaskClient, who: Account) -> Any:
    return client.post(MY_URL, headers=who.headers)


def _request_id(client: FlaskClient, who: Account) -> int:
    response = _ask(client, who)
    assert response.status_code == 201, response.get_json()
    request_id: int = response.get_json()["data"]["request"]["id"]
    return request_id


def _approve(client: FlaskClient, admin: Account, request_id: int) -> Any:
    return client.post(f"{ADMIN_URL}/{request_id}/approve", headers=admin.headers)


def _reject(client: FlaskClient, admin: Account, request_id: int, body: Any) -> Any:
    return client.post(f"{ADMIN_URL}/{request_id}/reject", json=body, headers=admin.headers)


def _role(email: str) -> str | None:
    db.session.expire_all()
    role: str | None = db.session.scalar(db.select(User.role).where(User.email == email))
    return role


# ----- POST /users/me/author-request -----


def test_without_a_token_is_401(client: FlaskClient) -> None:
    assert client.post(MY_URL).status_code == 401
    assert client.get(MY_URL).status_code == 401


def test_hiker_asks_and_gets_a_pending_request(client: FlaskClient, hiker: Account, side_effects: SideEffects) -> None:
    response = _ask(client, hiker)
    assert response.status_code == 201
    request = response.get_json()["data"]["request"]
    assert set(request) == {"id", "status", "rejection_reason", "created_at", "reviewed_at"}
    assert (request["status"], request["rejection_reason"], request["reviewed_at"]) == ("pending", None, None)
    assert TIMESTAMP.fullmatch(request["created_at"])
    assert response.headers["Cache-Control"] == "no-store"


def test_new_request_is_sent_to_the_admins(client: FlaskClient, hiker: Account, side_effects: SideEffects) -> None:
    def committed_before_emit(*_args: Any) -> None:
        assert committed_scalar(db.select(db.func.count()).select_from(RoleRequest)) == 1

    side_effects.emit_to_admins.side_effect = committed_before_emit
    request = _ask(client, hiker).get_json()["data"]["request"]
    side_effects.emit_to_admins.assert_called_once()
    event, payload = side_effects.emit_to_admins.call_args.args
    assert event == ServerEvent.ROLE_REQUEST_CREATED
    assert payload == {
        "request_id": request["id"],
        "user": {"id": hiker.id, "first_name": "Marko", "last_name": "Marković", "email": HIKER_EMAIL},
        "status": "pending",
        "created_at": request["created_at"],
    }
    side_effects.emit_to_user.assert_not_called()


def test_second_pending_request_is_409(client: FlaskClient, hiker: Account, side_effects: SideEffects) -> None:
    _request_id(client, hiker)
    response = _ask(client, hiker)
    assert (response.status_code, error_code(response)) == (409, "CONFLICT")
    assert side_effects.emit_to_admins.call_count == 1
    assert db.session.scalar(db.select(db.func.count()).select_from(RoleRequest)) == 1


def test_rejected_request_does_not_block_a_new_one(
    client: FlaskClient, hiker: Account, admin: Account, side_effects: SideEffects
) -> None:
    _reject(client, admin, _request_id(client, hiker), {"reason": "Not yet."})
    assert _ask(client, hiker).status_code == 201


@pytest.mark.parametrize("role", ["author", "admin"])
def test_author_or_admin_cannot_ask(
    client: FlaskClient, account: Callable[..., Account], role: str, side_effects: SideEffects
) -> None:
    response = _ask(client, account("someone@example.com", role))
    assert (response.status_code, error_code(response)) == (403, "FORBIDDEN")
    side_effects.emit_to_admins.assert_not_called()


# ----- GET /users/me/author-request -----


def test_no_request_is_null(client: FlaskClient, hiker: Account) -> None:
    response = client.get(MY_URL, headers=hiker.headers)
    assert response.status_code == 200
    assert response.get_json() == {"data": {"request": None}}


def test_my_latest_request_is_returned(
    client: FlaskClient, hiker: Account, admin: Account, side_effects: SideEffects
) -> None:
    _reject(client, admin, _request_id(client, hiker), {"reason": "Not yet."})
    newest = _request_id(client, hiker)
    request = client.get(MY_URL, headers=hiker.headers).get_json()["data"]["request"]
    assert (request["id"], request["status"]) == (newest, "pending")


def test_others_requests_are_not_mine(
    client: FlaskClient, hiker: Account, account: Callable[..., Account], side_effects: SideEffects
) -> None:
    _request_id(client, hiker)
    other = account("other@example.com", "hiker")
    assert client.get(MY_URL, headers=other.headers).get_json()["data"]["request"] is None


# ----- GET /admin/role-requests -----


def test_only_admins_see_the_requests(client: FlaskClient, hiker: Account) -> None:
    response = client.get(ADMIN_URL, headers=hiker.headers)
    assert (response.status_code, error_code(response)) == (403, "FORBIDDEN")


def test_pending_requests_oldest_first_with_the_requester(
    client: FlaskClient, account: Callable[..., Account], admin: Account, side_effects: SideEffects
) -> None:
    first = account("first@example.com", "hiker")
    second = account("second@example.com", "hiker")
    first_id, second_id = _request_id(client, first), _request_id(client, second)
    response = client.get(ADMIN_URL, headers=admin.headers)
    assert response.status_code == 200
    body = response.get_json()
    assert [item["id"] for item in body["data"]] == [first_id, second_id]
    assert body["meta"] == {"page": 1, "per_page": 20, "total": 2, "pages": 1}
    item = body["data"][0]
    assert item["user"] == {
        "id": first.id,
        "first_name": "Marko",
        "last_name": "Marković",
        "email": "first@example.com",
    }
    assert item["reviewed_by"] is None


def test_status_filter_and_newest_first_for_decided(
    client: FlaskClient, account: Callable[..., Account], admin: Account, side_effects: SideEffects
) -> None:
    ids = [_request_id(client, account(f"h{n}@example.com", "hiker")) for n in range(3)]
    _approve(client, admin, ids[0])
    _reject(client, admin, ids[1], {"reason": "No."})

    def listed(status: str) -> list[int]:
        body = client.get(f"{ADMIN_URL}?status={status}", headers=admin.headers).get_json()
        return [item["id"] for item in body["data"]]

    assert listed("pending") == [ids[2]]
    assert listed("approved") == [ids[0]]
    assert listed("rejected") == [ids[1]]
    assert listed("all") == list(reversed(ids))


def test_pagination_of_requests(
    client: FlaskClient, account: Callable[..., Account], admin: Account, side_effects: SideEffects
) -> None:
    ids = [_request_id(client, account(f"h{n}@example.com", "hiker")) for n in range(3)]
    body = client.get(f"{ADMIN_URL}?page=2&per_page=2", headers=admin.headers).get_json()
    assert [item["id"] for item in body["data"]] == [ids[2]]
    assert body["meta"] == {"page": 2, "per_page": 2, "total": 3, "pages": 2}


@pytest.mark.parametrize("query", ["status=open", "status=", "page=0", "per_page=101"])
def test_invalid_list_query_is_422(client: FlaskClient, admin: Account, query: str) -> None:
    response = client.get(f"{ADMIN_URL}?{query}", headers=admin.headers)
    assert (response.status_code, error_code(response)) == (422, "VALIDATION_ERROR")


# ----- approve -----


def test_approve_makes_the_requester_an_author_without_a_new_login(
    client: FlaskClient, hiker: Account, admin: Account, side_effects: SideEffects
) -> None:
    request_id = _request_id(client, hiker)
    response = _approve(client, admin, request_id)
    assert response.status_code == 200
    request = response.get_json()["data"]["request"]
    assert (request["status"], request["rejection_reason"], request["reviewed_by"]) == ("approved", None, admin.id)
    assert TIMESTAMP.fullmatch(request["reviewed_at"])
    assert request["user"]["id"] == hiker.id
    assert _role(HIKER_EMAIL) == "author"
    # The same token, issued while the user was a hiker, now carries the author role (read from the database).
    assert client.get(ME_URL, headers=hiker.headers).get_json()["data"]["user"]["role"] == "author"


def test_approve_tells_the_requester_and_the_admins_and_queues_the_email(
    client: FlaskClient, hiker: Account, admin: Account, side_effects: SideEffects
) -> None:
    request_id = _request_id(client, hiker)

    def committed_before_emit(*_args: Any) -> None:
        status = db.select(RoleRequest.status).where(RoleRequest.id == request_id)
        assert committed_scalar(status) == "approved"
        assert committed_scalar(db.select(User.role).where(User.id == hiker.id)) == "author"

    side_effects.emit_to_user.side_effect = committed_before_emit
    side_effects.enqueue_email.side_effect = committed_before_emit
    request = _approve(client, admin, request_id).get_json()["data"]["request"]
    expected = {
        "request_id": request_id,
        "user_id": hiker.id,
        "status": "approved",
        "rejection_reason": None,
        "reviewed_by": admin.id,
        "reviewed_at": request["reviewed_at"],
    }
    side_effects.emit_to_user.assert_called_once_with(hiker.id, ServerEvent.ROLE_REQUEST_REVIEWED, expected)
    assert side_effects.emit_to_admins.call_count == 2  # role_request.created, then role_request.reviewed
    side_effects.emit_to_admins.assert_called_with(ServerEvent.ROLE_REQUEST_REVIEWED, expected)
    side_effects.enqueue_email.assert_called_once_with(request_id)


def test_decision_stands_when_the_email_cannot_be_queued(
    client: FlaskClient, hiker: Account, admin: Account, side_effects: SideEffects
) -> None:
    side_effects.enqueue_email.side_effect = RuntimeError("queue down")
    response = _approve(client, admin, _request_id(client, hiker))
    assert response.status_code == 200
    assert _role(HIKER_EMAIL) == "author"


def test_approve_does_not_downgrade_an_account_that_became_admin(
    client: FlaskClient, hiker: Account, admin: Account, side_effects: SideEffects
) -> None:
    request_id = _request_id(client, hiker)
    db.session.execute(db.update(User).where(User.id == hiker.id).values(role="admin"))
    db.session.commit()
    assert _approve(client, admin, request_id).status_code == 200
    assert _role(HIKER_EMAIL) == "admin"


def test_decided_request_cannot_be_decided_again(
    client: FlaskClient, hiker: Account, admin: Account, side_effects: SideEffects
) -> None:
    request_id = _request_id(client, hiker)
    _approve(client, admin, request_id)
    for response in (_approve(client, admin, request_id), _reject(client, admin, request_id, {"reason": "No."})):
        assert (response.status_code, error_code(response)) == (409, "CONFLICT")
    side_effects.enqueue_email.assert_called_once()


@pytest.mark.parametrize("request_id", ["999", "2147483647"])
def test_unknown_request_is_404(client: FlaskClient, admin: Account, request_id: str) -> None:
    response = client.post(f"{ADMIN_URL}/{request_id}/approve", headers=admin.headers)
    assert (response.status_code, error_code(response)) == (404, "NOT_FOUND")


@pytest.mark.parametrize("request_id", ["0", "-1", "2147483648", "abc"])
def test_invalid_request_id_is_404(client: FlaskClient, admin: Account, request_id: str) -> None:
    assert client.post(f"{ADMIN_URL}/{request_id}/approve", headers=admin.headers).status_code == 404


def test_only_admins_decide(
    client: FlaskClient, hiker: Account, account: Callable[..., Account], side_effects: SideEffects
) -> None:
    request_id = _request_id(client, hiker)
    author = account("author@example.com", "author")
    assert _approve(client, author, request_id).status_code == 403
    assert _reject(client, hiker, request_id, {"reason": "No."}).status_code == 403
    assert _role(HIKER_EMAIL) == "hiker"


# ----- reject -----


def test_reject_stores_the_trimmed_reason_and_keeps_the_role(
    client: FlaskClient, hiker: Account, admin: Account, side_effects: SideEffects
) -> None:
    request_id = _request_id(client, hiker)
    response = _reject(client, admin, request_id, {"reason": "  Profile is incomplete.  "})
    assert response.status_code == 200
    request = response.get_json()["data"]["request"]
    assert (request["status"], request["rejection_reason"]) == ("rejected", "Profile is incomplete.")
    assert _role(HIKER_EMAIL) == "hiker"
    payload = side_effects.emit_to_user.call_args.args[2]
    assert (payload["status"], payload["rejection_reason"]) == ("rejected", "Profile is incomplete.")
    side_effects.emit_to_admins.assert_called_with(ServerEvent.ROLE_REQUEST_REVIEWED, payload)
    side_effects.enqueue_email.assert_called_once_with(request_id)
    mine = client.get(MY_URL, headers=hiker.headers).get_json()["data"]["request"]
    assert (mine["status"], mine["rejection_reason"]) == ("rejected", "Profile is incomplete.")


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"reason": ""},
        {"reason": "   "},
        {"reason": None},
        {"reason": 5},
        {"reason": "x" * 501},
        {"reason": "bad\x00"},
        {"reason": "ok", "extra": 1},
    ],
)
def test_reject_without_a_valid_reason_is_422(
    client: FlaskClient, hiker: Account, admin: Account, side_effects: SideEffects, body: dict[str, Any]
) -> None:
    request_id = _request_id(client, hiker)
    response = _reject(client, admin, request_id, body)
    assert (response.status_code, error_code(response)) == (422, "VALIDATION_ERROR")
    db.session.expire_all()
    assert db.session.scalar(db.select(RoleRequest.status).where(RoleRequest.id == request_id)) == "pending"
    side_effects.emit_to_user.assert_not_called()


def test_reject_body_that_is_not_an_object_is_400(
    client: FlaskClient, hiker: Account, admin: Account, side_effects: SideEffects
) -> None:
    request_id = _request_id(client, hiker)
    response = client.post(f"{ADMIN_URL}/{request_id}/reject", data=b"[]", headers=admin.headers)
    assert (response.status_code, error_code(response)) == (400, "BAD_REQUEST")


def test_reason_of_500_characters_is_accepted(
    client: FlaskClient, hiker: Account, admin: Account, side_effects: SideEffects
) -> None:
    response = _reject(client, admin, _request_id(client, hiker), {"reason": "x" * 500})
    assert response.status_code == 200
