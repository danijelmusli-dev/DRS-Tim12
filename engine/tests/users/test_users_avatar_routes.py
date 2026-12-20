"""PUT and DELETE /api/users/me/avatar: my profile picture (REQ-21)."""

import io
import os
from collections.abc import Callable
from typing import Any
from unittest.mock import patch

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app.config import MAX_CONTENT_LENGTH_BYTES
from app.extensions import db
from app.uploads.models import MAX_IMAGE_BYTES, Image
from app.users.models import User
from tests.auth.conftest import EMAIL, bearer, log_in, make_user  # noqa: F401
from tests.c1_fixtures import users_db  # noqa: F401
from tests.uploads.conftest import JPEG, PNG, WEBP

pytestmark = pytest.mark.integration

URL = "/api/users/me/avatar"
ME_URL = "/api/auth/me"
OTHER_EMAIL = "ana@example.com"


@pytest.fixture
def client(users_db: Flask) -> FlaskClient:  # noqa: F811
    return users_db.test_client()


@pytest.fixture
def token(client: FlaskClient, make_user: Callable[..., User]) -> str:  # noqa: F811
    make_user()
    return log_in(client)


def _put(client: FlaskClient, token: str | None, data: bytes, filename: str = "me.png", field: str = "image") -> Any:
    return client.put(
        URL,
        data={field: (io.BytesIO(data), filename)},
        content_type="multipart/form-data",
        headers=bearer(token) if token else {},
    )


def _image_ids() -> list[int]:
    db.session.expire_all()
    return list(db.session.scalars(db.select(Image.id).order_by(Image.id)))


def _avatar_url() -> str | None:
    db.session.expire_all()
    url: str | None = db.session.scalar(db.select(User.avatar_url).where(User.email == EMAIL))
    return url


# ----- PUT -----


def test_without_a_token_is_401_and_nothing_is_stored(client: FlaskClient) -> None:
    assert _put(client, None, PNG).status_code == 401
    assert _image_ids() == []


@pytest.mark.parametrize(("data", "content_type"), [(PNG, "image/png"), (JPEG, "image/jpeg"), (WEBP, "image/webp")])
def test_supported_image_becomes_the_avatar(client: FlaskClient, token: str, data: bytes, content_type: str) -> None:
    response = _put(client, token, data)
    assert response.status_code == 200
    avatar_url = response.get_json()["data"]["user"]["avatar_url"]
    assert avatar_url == f"/api/images/{_image_ids()[0]}"
    assert _avatar_url() == avatar_url
    assert client.get(ME_URL, headers=bearer(token)).get_json()["data"]["user"]["avatar_url"] == avatar_url
    image = client.get(avatar_url)  # public: an <img> tag sends no token
    assert (image.status_code, image.mimetype, image.data) == (200, content_type, data)


def test_image_belongs_to_the_user(client: FlaskClient, token: str) -> None:
    _put(client, token, PNG)
    db.session.expire_all()
    owner = db.session.scalar(db.select(Image.owner_id))
    assert owner == db.session.scalar(db.select(User.id).where(User.email == EMAIL))


def test_new_avatar_replaces_and_deletes_the_old_image(client: FlaskClient, token: str) -> None:
    first_url = _put(client, token, PNG).get_json()["data"]["user"]["avatar_url"]
    second_url = _put(client, token, JPEG, "me.jpg").get_json()["data"]["user"]["avatar_url"]
    assert second_url != first_url
    assert len(_image_ids()) == 1
    assert client.get(first_url).status_code == 404
    assert client.get(second_url).status_code == 200


def test_type_is_read_from_the_content_not_from_the_name(client: FlaskClient, token: str) -> None:
    assert _put(client, token, b"just text, not an image", "me.png").status_code == 415
    assert _put(client, token, PNG, "me.exe").status_code == 200


@pytest.mark.parametrize(
    ("data", "status"),
    [
        (b"", 422),
        (b"GIF89a" + b"\x00" * 16, 415),
        (b"<svg xmlns='http://www.w3.org/2000/svg'/>", 415),
        (b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 16, 415),
        (os.urandom(MAX_IMAGE_BYTES + 1), 413),
        (os.urandom(MAX_CONTENT_LENGTH_BYTES + 1), 413),
    ],
)
def test_unacceptable_file_keeps_the_current_avatar(client: FlaskClient, token: str, data: bytes, status: int) -> None:
    current = _put(client, token, PNG).get_json()["data"]["user"]["avatar_url"]
    assert _put(client, token, data).status_code == status
    assert _avatar_url() == current
    assert len(_image_ids()) == 1


def test_file_of_exactly_5_mb_is_accepted(client: FlaskClient, token: str) -> None:
    assert _put(client, token, PNG + os.urandom(MAX_IMAGE_BYTES - len(PNG))).status_code == 200


def test_missing_or_misnamed_field_is_422(client: FlaskClient, token: str) -> None:
    for response in (_put(client, token, PNG, field="file"), client.put(URL, headers=bearer(token), json={})):
        assert response.status_code == 422
        assert set(response.get_json()["error"]["details"]) == {"image"}
    assert _image_ids() == []


def test_failed_save_leaves_no_new_image_and_keeps_the_old_avatar(client: FlaskClient, token: str) -> None:
    current = _put(client, token, PNG).get_json()["data"]["user"]["avatar_url"]
    with patch("app.users.profile.db.session.commit", side_effect=RuntimeError("database went away")):
        assert _put(client, token, JPEG).status_code == 500
    assert _avatar_url() == current
    assert len(_image_ids()) == 1
    assert client.get(current).status_code == 200


def test_failing_cleanup_of_the_old_image_does_not_fail_the_upload(client: FlaskClient, token: str) -> None:
    _put(client, token, PNG)
    with patch("app.users.profile.delete_image", side_effect=OSError("disk gone")):
        response = _put(client, token, JPEG)
    assert response.status_code == 200
    assert _avatar_url() == response.get_json()["data"]["user"]["avatar_url"]


def test_failing_cleanup_does_not_hide_the_original_error(client: FlaskClient, token: str) -> None:
    with (
        patch("app.users.profile.db.session.commit", side_effect=RuntimeError("database went away")),
        patch("app.users.profile.delete_image", side_effect=OSError("disk gone")),
    ):
        assert _put(client, token, PNG).status_code == 500


def test_failing_cleanup_does_not_fail_the_removal(client: FlaskClient, token: str) -> None:
    _put(client, token, PNG)
    with patch("app.users.profile.delete_image", side_effect=OSError("disk gone")):
        assert client.delete(URL, headers=bearer(token)).status_code == 204
    assert _avatar_url() is None


def test_avatar_response_has_no_password_hash_and_is_not_cacheable(client: FlaskClient, token: str) -> None:
    response = _put(client, token, PNG)
    assert "password" not in str(response.get_json())
    assert response.headers["Cache-Control"] == "no-store"


def test_avatar_of_one_user_is_not_touched_by_another(
    client: FlaskClient,
    token: str,
    make_user: Callable[..., User],  # noqa: F811
) -> None:
    mine = _put(client, token, PNG).get_json()["data"]["user"]["avatar_url"]
    make_user(OTHER_EMAIL)
    other_token = log_in(client, OTHER_EMAIL)
    _put(client, other_token, JPEG)
    assert client.get(mine).status_code == 200
    assert _avatar_url() == mine
    assert len(_image_ids()) == 2


# ----- DELETE -----


def test_delete_without_a_token_is_401(client: FlaskClient) -> None:
    assert client.delete(URL).status_code == 401


def test_delete_removes_the_avatar_and_the_image(client: FlaskClient, token: str) -> None:
    url = _put(client, token, PNG).get_json()["data"]["user"]["avatar_url"]
    response = client.delete(URL, headers=bearer(token))
    assert (response.status_code, response.data) == (204, b"")
    assert _avatar_url() is None
    assert _image_ids() == []
    assert client.get(url).status_code == 404
    assert client.get(ME_URL, headers=bearer(token)).get_json()["data"]["user"]["avatar_url"] is None


def test_delete_without_an_avatar_is_204(client: FlaskClient, token: str) -> None:
    assert client.delete(URL, headers=bearer(token)).status_code == 204
    assert client.delete(URL, headers=bearer(token)).status_code == 204


def test_avatar_methods_other_than_put_and_delete_are_405(client: FlaskClient, token: str) -> None:
    assert client.post(URL, headers=bearer(token)).status_code == 405
    assert client.get(URL, headers=bearer(token)).status_code == 405


def test_max_image_size_fits_in_the_request_limit() -> None:
    """A 5 MB file plus multipart framing must stay under the request limit, or the 413 would come too early."""
    assert MAX_IMAGE_BYTES < MAX_CONTENT_LENGTH_BYTES
