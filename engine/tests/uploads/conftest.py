"""Fixtures for the uploads tests."""

import io

import pytest
from flask import Flask, Response, request
from flask.testing import FlaskClient
from werkzeug.datastructures import FileStorage

from app.auth.decorators import login_required
from app.common.errors import ValidationFailed
from app.common.responses import created
from app.uploads import services
from app.uploads.routes import bp as uploads_bp
from tests.auth.conftest import make_user  # noqa: F401
from tests.c1_fixtures import users_db  # noqa: F401

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 16
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 16
UPLOAD_URL = "/_test/upload"


def file_of(data: bytes, filename: str = "photo.png") -> FileStorage:
    return FileStorage(stream=io.BytesIO(data), filename=filename)


@pytest.fixture
def images_app(users_db: Flask) -> Flask:  # noqa: F811
    """``users_db`` plus a stand-in for the endpoint of another module that receives a file and calls ``upload_image``."""
    if "uploads" not in users_db.blueprints:
        users_db.register_blueprint(uploads_bp)

    @users_db.post(UPLOAD_URL)
    @login_required
    def upload() -> tuple[Response, int]:
        file = request.files.get("image")
        if file is None:
            raise ValidationFailed(details={"image": ["Required."]})
        return created({"image_url": services.upload_image(file)})

    return users_db


@pytest.fixture
def images_client(images_app: Flask) -> FlaskClient:
    return images_app.test_client()
