"""upload_image and delete_image with an in-memory storage (module-interfaces.md, C1): rules, owner and URLs."""

import pytest
from flask import Flask, g

from app.auth.types import AuthenticatedUser
from app.common.errors import PayloadTooLarge, UnsupportedMediaType, ValidationFailed
from app.uploads.models import MAX_IMAGE_BYTES
from app.uploads.services import delete_image, detect_content_type, get_image, upload_image
from app.uploads.storage import StoredImage
from tests.uploads.conftest import JPEG, PNG, WEBP, file_of


class MemoryStorage:
    def __init__(self) -> None:
        self.images: dict[int, tuple[int, str, bytes]] = {}
        self.next_id = 1

    def save(self, owner_id: int, content_type: str, data: bytes) -> int:
        image_id = self.next_id
        self.next_id += 1
        self.images[image_id] = (owner_id, content_type, data)
        return image_id

    def load(self, image_id: int) -> StoredImage | None:
        found = self.images.get(image_id)
        return None if found is None else StoredImage(content_type=found[1], data=found[2])

    def delete(self, image_id: int) -> None:
        self.images.pop(image_id, None)


@pytest.fixture
def storage() -> MemoryStorage:
    return MemoryStorage()


@pytest.mark.parametrize(("data", "expected"), [(PNG, "image/png"), (JPEG, "image/jpeg"), (WEBP, "image/webp")])
def test_supported_images_are_stored_with_the_detected_type(storage: MemoryStorage, data: bytes, expected: str) -> None:
    url = upload_image(file_of(data), owner_id=7, storage=storage)
    assert url == "/api/images/1"
    assert storage.images[1] == (7, expected, data)


def test_every_upload_is_a_new_image(storage: MemoryStorage) -> None:
    first = upload_image(file_of(PNG), owner_id=7, storage=storage)
    second = upload_image(file_of(PNG), owner_id=7, storage=storage)
    assert first != second


def test_type_is_checked_by_content_not_by_name(storage: MemoryStorage) -> None:
    with pytest.raises(UnsupportedMediaType):
        upload_image(file_of(b"<?php echo 1; ?>", filename="shell.png"), owner_id=7, storage=storage)
    assert not storage.images


def test_a_png_name_does_not_make_a_jpeg_a_png(storage: MemoryStorage) -> None:
    upload_image(file_of(JPEG, filename="x.png"), owner_id=7, storage=storage)
    assert storage.images[1][1] == "image/jpeg"


def test_empty_file_is_a_validation_error(storage: MemoryStorage) -> None:
    with pytest.raises(ValidationFailed):
        upload_image(file_of(b""), owner_id=7, storage=storage)


def test_image_over_5_mb_is_rejected_and_not_stored(storage: MemoryStorage) -> None:
    with pytest.raises(PayloadTooLarge):
        upload_image(file_of(PNG + b"\x00" * (MAX_IMAGE_BYTES - len(PNG) + 1)), owner_id=7, storage=storage)
    assert not storage.images


def test_image_of_exactly_5_mb_is_accepted(storage: MemoryStorage) -> None:
    assert upload_image(file_of(PNG + b"\x00" * (MAX_IMAGE_BYTES - len(PNG))), owner_id=7, storage=storage)


@pytest.mark.parametrize(
    "data",
    [
        b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 16,
        b"RIFF\x24\x00\x00\x00AVI LIST" + b"\x00" * 16,
        b"GIF89a" + b"\x00" * 16,
        b"<svg xmlns='http://www.w3.org/2000/svg'/>",
        b"<html></html>",
        b"RIFF",
    ],
)
def test_other_formats_are_rejected(storage: MemoryStorage, data: bytes) -> None:
    with pytest.raises(UnsupportedMediaType):
        upload_image(file_of(data), owner_id=7, storage=storage)


def test_owner_defaults_to_the_current_user(app: Flask, storage: MemoryStorage) -> None:
    with app.test_request_context():
        g.current_user = AuthenticatedUser(id=42, role="hiker")
        upload_image(file_of(PNG), storage=storage)
    assert storage.images[1][0] == 42


def test_owner_is_needed_outside_a_request(storage: MemoryStorage) -> None:
    with pytest.raises(RuntimeError):
        upload_image(file_of(PNG), storage=storage)


def test_delete_image_removes_only_the_image_behind_an_own_url(storage: MemoryStorage) -> None:
    first = upload_image(file_of(PNG), owner_id=7, storage=storage)
    second = upload_image(file_of(PNG), owner_id=7, storage=storage)
    delete_image(first, storage=storage)
    assert list(storage.images) == [2]
    assert get_image(2, storage=storage) is not None
    assert second == "/api/images/2"


@pytest.mark.parametrize(
    "url",
    [
        "",
        "/api/images/",
        "/api/images/abc",
        "/api/images/-1",
        "/api/images/1/2",
        "/api/images/1?x=1",
        "/api/images/١",
        "/api/images/99999999999",
        "https://example.com/api/images/1",
        "api/images/1",
        " /api/images/1",
    ],
)
def test_delete_image_ignores_urls_that_are_not_ours(storage: MemoryStorage, url: str) -> None:
    upload_image(file_of(PNG), owner_id=7, storage=storage)
    delete_image(url, storage=storage)
    assert list(storage.images) == [1]


def test_delete_image_is_idempotent(storage: MemoryStorage) -> None:
    url = upload_image(file_of(PNG), owner_id=7, storage=storage)
    delete_image(url, storage=storage)
    delete_image(url, storage=storage)
    assert not storage.images


@pytest.mark.parametrize(("data", "expected"), [(PNG, "image/png"), (JPEG, "image/jpeg"), (WEBP, "image/webp")])
def test_detect_content_type(data: bytes, expected: str) -> None:
    assert detect_content_type(data[:12]) == expected
