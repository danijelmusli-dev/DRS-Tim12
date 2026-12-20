"""Image storage in PostgreSQL and ``GET /api/images/{id}`` (REQ-21, REQ-23, REQ-28, REQ-52; decision O3)."""

import io
import os
from collections.abc import Callable
from datetime import date

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy.exc import OperationalError

from app.extensions import db
from app.uploads import services
from app.uploads import storage as storage_module
from app.uploads.models import MAX_IMAGE_BYTES, Image
from app.uploads.storage import DatabaseImageStorage, OwnerNotFoundError
from app.users.models import User
from tests.auth.conftest import bearer, log_in
from tests.uploads.conftest import JPEG, PNG, UPLOAD_URL, WEBP, file_of

pytestmark = pytest.mark.integration

ONE_MB = 1024 * 1024


def _png(size: int) -> bytes:
    return PNG + os.urandom(size - len(PNG))


def _upload(client: FlaskClient, token: str, data: bytes, filename: str = "photo.png") -> object:
    return client.post(
        UPLOAD_URL,
        data={"image": (io.BytesIO(data), filename)},
        content_type="multipart/form-data",
        headers=bearer(token),
    )


def _login(client: FlaskClient, make_user: Callable[..., User]) -> str:
    make_user()
    return log_in(client)


# ----- upload then read: the acceptance cases of T-1.4 -----


def test_a_1_mb_png_is_stored_and_its_url_returns_the_same_bytes(
    images_client: FlaskClient, make_user: Callable[..., User]
) -> None:
    token = _login(images_client, make_user)
    data = _png(ONE_MB)
    response = _upload(images_client, token, data)
    assert response.status_code == 201  # type: ignore[attr-defined]
    url = response.get_json()["data"]["image_url"]  # type: ignore[attr-defined]
    assert url.startswith("/api/images/")
    image = images_client.get(url)
    assert image.status_code == 200
    assert image.data == data
    assert image.mimetype == "image/png"


@pytest.mark.parametrize(("data", "mimetype"), [(JPEG, "image/jpeg"), (WEBP, "image/webp")])
def test_jpeg_and_webp_come_back_with_their_type(
    images_client: FlaskClient, make_user: Callable[..., User], data: bytes, mimetype: str
) -> None:
    token = _login(images_client, make_user)
    url = _upload(images_client, token, data).get_json()["data"]["image_url"]  # type: ignore[attr-defined]
    response = images_client.get(url)
    assert response.mimetype == mimetype
    assert response.data == data


def test_a_6_mb_file_is_413(images_client: FlaskClient, make_user: Callable[..., User]) -> None:
    token = _login(images_client, make_user)
    response = _upload(images_client, token, _png(6 * ONE_MB))
    assert response.status_code == 413  # type: ignore[attr-defined]
    assert response.get_json()["error"]["code"] == "PAYLOAD_TOO_LARGE"  # type: ignore[attr-defined]
    assert db.session.query(Image).count() == 0


def test_a_file_just_over_5_mb_is_413_and_exactly_5_mb_is_accepted(
    images_client: FlaskClient, make_user: Callable[..., User]
) -> None:
    token = _login(images_client, make_user)
    assert _upload(images_client, token, _png(MAX_IMAGE_BYTES + 1)).status_code == 413  # type: ignore[attr-defined]
    assert _upload(images_client, token, _png(MAX_IMAGE_BYTES)).status_code == 201  # type: ignore[attr-defined]


def test_a_text_file_named_png_is_415(images_client: FlaskClient, make_user: Callable[..., User]) -> None:
    token = _login(images_client, make_user)
    response = _upload(images_client, token, b"this is only text", "fake.png")
    assert response.status_code == 415  # type: ignore[attr-defined]
    assert response.get_json()["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"  # type: ignore[attr-defined]
    assert db.session.query(Image).count() == 0


def test_an_empty_file_is_422(images_client: FlaskClient, make_user: Callable[..., User]) -> None:
    token = _login(images_client, make_user)
    assert _upload(images_client, token, b"").status_code == 422  # type: ignore[attr-defined]


# ----- what is stored -----


def test_the_owner_is_the_logged_in_user_and_the_row_is_complete(
    images_client: FlaskClient, make_user: Callable[..., User]
) -> None:
    user = make_user()
    token = log_in(images_client)
    data = _png(2048)
    url = _upload(images_client, token, data).get_json()["data"]["image_url"]  # type: ignore[attr-defined]
    image = db.session.get(Image, int(url.rsplit("/", 1)[1]))
    assert image is not None
    assert (image.owner_id, image.content_type, image.size_bytes, image.data) == (user.id, "image/png", 2048, data)


def test_the_type_comes_from_the_bytes_not_from_the_name(
    images_client: FlaskClient, make_user: Callable[..., User]
) -> None:
    token = _login(images_client, make_user)
    url = _upload(images_client, token, JPEG, "photo.png").get_json()["data"]["image_url"]  # type: ignore[attr-defined]
    assert images_client.get(url).mimetype == "image/jpeg"


def test_deleting_the_owner_deletes_the_images(images_client: FlaskClient, make_user: Callable[..., User]) -> None:
    user = make_user()
    token = log_in(images_client)
    url = _upload(images_client, token, PNG).get_json()["data"]["image_url"]  # type: ignore[attr-defined]
    db.session.delete(user)
    db.session.commit()
    assert images_client.get(url).status_code == 404


def test_an_unknown_owner_is_refused(images_app: Flask) -> None:
    with pytest.raises(OwnerNotFoundError):
        services.upload_image(file_of(PNG), owner_id=999_999)


def test_saving_an_image_does_not_commit_the_callers_unfinished_changes(
    images_app: Flask, make_user: Callable[..., User]
) -> None:
    user = make_user()
    user.first_name = "Changed"  # staged in the caller's session, not committed
    services.upload_image(file_of(PNG), owner_id=user.id)
    db.session.rollback()
    db.session.expire_all()
    stored = db.session.get(User, user.id)
    assert stored is not None
    assert stored.first_name == "Marko"
    assert db.session.query(Image).count() == 1


# ----- reading -----


def test_reading_needs_no_token_and_sends_the_safety_headers(
    images_client: FlaskClient, make_user: Callable[..., User]
) -> None:
    token = _login(images_client, make_user)
    url = _upload(images_client, token, PNG).get_json()["data"]["image_url"]  # type: ignore[attr-defined]
    response = images_client.get(url)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "public, max-age=31536000, immutable"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Content-Security-Policy"] == "default-src 'none'"


@pytest.mark.parametrize("path", ["/api/images/999999", "/api/images/0", "/api/images/-1", "/api/images/99999999999"])
def test_missing_or_impossible_ids_are_404(images_client: FlaskClient, path: str) -> None:
    response = images_client.get(path)
    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "NOT_FOUND"


def test_a_non_numeric_id_is_404(images_client: FlaskClient) -> None:
    assert images_client.get("/api/images/abc").status_code == 404


def test_images_cannot_be_written_through_the_route(images_client: FlaskClient) -> None:
    for method in (images_client.post, images_client.put, images_client.delete):
        assert method("/api/images/1").status_code == 405


def test_uploading_needs_a_login_in_the_calling_endpoint(images_client: FlaskClient) -> None:
    response = images_client.post(
        UPLOAD_URL, data={"image": (io.BytesIO(PNG), "a.png")}, content_type="multipart/form-data"
    )
    assert response.status_code == 401


# ----- delete_image -----


def test_delete_image_removes_the_image_and_is_idempotent(
    images_client: FlaskClient, make_user: Callable[..., User]
) -> None:
    token = _login(images_client, make_user)
    keep = _upload(images_client, token, PNG).get_json()["data"]["image_url"]  # type: ignore[attr-defined]
    drop = _upload(images_client, token, JPEG).get_json()["data"]["image_url"]  # type: ignore[attr-defined]
    services.delete_image(drop)
    services.delete_image(drop)
    assert images_client.get(drop).status_code == 404
    assert images_client.get(keep).status_code == 200


@pytest.mark.parametrize("url", ["", "/api/images/99999999999", "/api/images/abc", "https://example.com/api/images/1"])
def test_delete_image_ignores_unknown_and_foreign_urls(images_app: Flask, url: str) -> None:
    services.delete_image(url)


def test_delete_image_commits_on_its_own(images_app: Flask, make_user: Callable[..., User]) -> None:
    user = make_user()
    url = services.upload_image(file_of(PNG), owner_id=user.id)
    user.first_name = "Changed"  # unfinished change of the caller
    services.delete_image(url)
    db.session.rollback()
    db.session.expire_all()
    assert db.session.query(Image).count() == 0
    stored = db.session.get(User, user.id)
    assert stored is not None
    assert stored.first_name == "Marko"


# ----- review findings: caching, hostile content, storage edges -----


def _stored_url(client: FlaskClient, make_user: Callable[..., User], data: bytes = PNG) -> str:
    token = _login(client, make_user)
    return _upload(client, token, data).get_json()["data"]["image_url"]  # type: ignore[attr-defined, no-any-return]


def test_the_etag_is_sent_and_a_matching_request_gets_304_without_a_body(
    images_client: FlaskClient, make_user: Callable[..., User]
) -> None:
    url = _stored_url(images_client, make_user)
    first = images_client.get(url)
    etag = first.headers["ETag"]
    assert etag == f'"{url.rsplit("/", 1)[1]}"'
    for header in (etag, f"W/{etag}", f'"other", {etag}', "*"):
        again = images_client.get(url, headers={"If-None-Match": header})
        assert again.status_code == 304
        assert again.data == b""
        assert again.headers["ETag"] == etag
        assert again.headers["Cache-Control"] == "public, max-age=31536000, immutable"


def test_a_different_etag_gets_the_full_image(images_client: FlaskClient, make_user: Callable[..., User]) -> None:
    url = _stored_url(images_client, make_user)
    response = images_client.get(url, headers={"If-None-Match": '"999"'})
    assert response.status_code == 200
    assert response.data == PNG


def test_a_missing_image_is_404_even_with_an_etag(images_client: FlaskClient) -> None:
    assert images_client.get("/api/images/424242", headers={"If-None-Match": '"424242"'}).status_code == 404


def test_head_returns_the_headers_without_a_body(images_client: FlaskClient, make_user: Callable[..., User]) -> None:
    url = _stored_url(images_client, make_user)
    response = images_client.head(url)
    assert response.status_code == 200
    assert response.data == b""
    assert response.mimetype == "image/png"


def test_a_polyglot_is_served_as_an_image_with_the_lockdown_headers(
    images_client: FlaskClient, make_user: Callable[..., User]
) -> None:
    polyglot = JPEG + b"<script>alert(1)</script>"
    response = images_client.get(_stored_url(images_client, make_user, polyglot))
    assert response.mimetype == "image/jpeg"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Content-Security-Policy"] == "default-src 'none'"
    assert response.data == polyglot


def test_a_5_mb_image_comes_back_byte_for_byte(images_client: FlaskClient, make_user: Callable[..., User]) -> None:
    data = _png(MAX_IMAGE_BYTES)
    assert images_client.get(_stored_url(images_client, make_user, data)).data == data


@pytest.mark.parametrize("image_id", [0, -1, 2**31, 2**63])
def test_the_storage_answers_impossible_ids_without_querying(images_app: Flask, image_id: int) -> None:
    storage = DatabaseImageStorage()
    assert storage.load(image_id) is None
    assert storage.content_type_of(image_id) is None
    storage.delete(image_id)  # must not raise


def test_an_owner_that_is_not_committed_yet_is_refused(images_app: Flask) -> None:
    user = User(
        first_name="Ana",
        last_name="Anić",
        email="new@example.com",
        password_hash="x",
        birth_date=date(1990, 1, 1),
        gender="female",
        country="Srbija",
        street="Ulica",
        street_number="1",
        role="hiker",
    )
    db.session.add(user)
    db.session.flush()  # visible only to the caller's own connection
    with pytest.raises(OwnerNotFoundError):
        services.upload_image(file_of(PNG), owner_id=user.id)
    db.session.rollback()


def test_the_pool_survives_many_failed_uploads(images_app: Flask, make_user: Callable[..., User]) -> None:
    user = make_user()
    for _ in range(30):
        with pytest.raises(OwnerNotFoundError):
            services.upload_image(file_of(PNG), owner_id=999_999)
    assert services.upload_image(file_of(PNG), owner_id=user.id)


def test_a_row_lock_held_by_the_caller_on_the_owner_ends_in_an_error_not_a_hang(
    images_app: Flask, make_user: Callable[..., User], monkeypatch: pytest.MonkeyPatch
) -> None:
    user = make_user()
    monkeypatch.setattr(storage_module, "SAVE_LOCK_TIMEOUT_MS", 200)
    db.session.execute(db.select(User).where(User.id == user.id).with_for_update())
    with pytest.raises(OperationalError):
        services.upload_image(file_of(PNG), owner_id=user.id)
    db.session.rollback()


def test_the_real_app_registers_the_route_and_serves_images(images_app: Flask, make_user: Callable[..., User]) -> None:
    """``create_app`` alone (``blueprints.py``) exposes the route; the tests register nothing by hand."""
    assert "uploads" in images_app.blueprints
    user = make_user()
    url = services.upload_image(file_of(PNG), owner_id=user.id)
    response = images_app.test_client().get(url)
    assert response.status_code == 200
    assert response.data == PNG
