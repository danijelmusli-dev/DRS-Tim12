"""Stub behaviour of upload_image and delete_image (module-interfaces.md, C1)."""

import io

import pytest
from werkzeug.datastructures import FileStorage

from app.common.errors import PayloadTooLarge, UnsupportedMediaType, ValidationFailed
from app.uploads.models import MAX_IMAGE_BYTES
from app.uploads.services import delete_image, detect_content_type, upload_image

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 16
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 16


def _file(data: bytes, filename: str = "photo.png") -> FileStorage:
    return FileStorage(stream=io.BytesIO(data), filename=filename)


@pytest.mark.parametrize("data", [PNG, JPEG, WEBP])
def test_supported_images_return_an_url(data: bytes) -> None:
    assert upload_image(_file(data)).startswith("/api/images/")


def test_type_is_checked_by_content_not_by_name() -> None:
    with pytest.raises(UnsupportedMediaType):
        upload_image(_file(b"<?php echo 1; ?>", filename="shell.png"))


def test_empty_file_is_a_validation_error() -> None:
    with pytest.raises(ValidationFailed):
        upload_image(_file(b""))


def test_image_over_5_mb_is_rejected() -> None:
    with pytest.raises(PayloadTooLarge):
        upload_image(_file(PNG + b"\x00" * MAX_IMAGE_BYTES))


def test_image_of_exactly_5_mb_is_accepted() -> None:
    assert upload_image(_file(PNG + b"\x00" * (MAX_IMAGE_BYTES - len(PNG))))


def test_delete_image_is_idempotent_and_ignores_foreign_urls() -> None:
    delete_image("/api/images/0")
    delete_image("/api/images/0")
    delete_image("https://example.com/x.png")
    delete_image("")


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
def test_other_formats_are_rejected(data: bytes) -> None:
    with pytest.raises(UnsupportedMediaType):
        upload_image(_file(data))


def test_one_byte_over_5_mb_is_rejected() -> None:
    with pytest.raises(PayloadTooLarge):
        upload_image(_file(PNG + b"\x00" * (MAX_IMAGE_BYTES - len(PNG) + 1)))


@pytest.mark.parametrize(("data", "expected"), [(PNG, "image/png"), (JPEG, "image/jpeg"), (WEBP, "image/webp")])
def test_detect_content_type(data: bytes, expected: str) -> None:
    assert detect_content_type(data[:12]) == expected
