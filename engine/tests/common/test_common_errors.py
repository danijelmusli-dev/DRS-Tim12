"""Error envelope (conventions.md §2, §3; CLAUDE.md §7: no internals in responses)."""

from collections.abc import Callable

import pytest
from flask import Flask, abort
from flask.testing import FlaskClient
from flask.typing import ResponseReturnValue
from flask_jwt_extended import jwt_required
from marshmallow import Schema, fields
from redis.exceptions import AuthenticationError, ReadOnlyError, RedisError, ResponseError
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.exc import OperationalError

from app.common.errors import (
    AccountLocked,
    ApiError,
    BadRequest,
    Conflict,
    ErrorCode,
    Forbidden,
    MethodNotAllowed,
    NotFound,
    PayloadTooLarge,
    ServiceUnavailable,
    Unauthorized,
    UnsupportedMediaType,
    ValidationFailed,
    validation_details,
)

SECRET_DETAIL = "password=hunter2 at /srv/engine/app/secret.py line 12"


def _add_route(app: Flask, view: Callable[[], ResponseReturnValue], methods: list[str] | None = None) -> None:
    app.add_url_rule("/api/_test", "_test", view, methods=methods or ["GET"])


def _error(client: FlaskClient, path: str = "/api/_test", method: str = "GET") -> tuple[int, dict[str, object]]:
    response = client.open(path, method=method)
    body = response.get_json()
    assert isinstance(body, dict)
    assert set(body) == {"error"}
    error = body["error"]
    assert isinstance(error, dict)
    return response.status_code, error


def test_unknown_route_gives_not_found_envelope(client: FlaskClient) -> None:
    status, error = _error(client, "/api/does-not-exist")

    assert status == 404
    assert error == {"code": "NOT_FOUND", "message": "The resource was not found."}


def test_wrong_method_gives_405_with_allow_header(client: FlaskClient) -> None:
    response = client.post("/api/health")

    assert response.status_code == 405
    assert response.get_json()["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert "GET" in response.headers["Allow"]


@pytest.mark.parametrize(
    ("error_class", "status", "code"),
    [
        (BadRequest, 400, "BAD_REQUEST"),
        (Unauthorized, 401, "UNAUTHORIZED"),
        (Forbidden, 403, "FORBIDDEN"),
        (NotFound, 404, "NOT_FOUND"),
        (MethodNotAllowed, 405, "METHOD_NOT_ALLOWED"),
        (Conflict, 409, "CONFLICT"),
        (PayloadTooLarge, 413, "PAYLOAD_TOO_LARGE"),
        (UnsupportedMediaType, 415, "UNSUPPORTED_MEDIA_TYPE"),
        (ValidationFailed, 422, "VALIDATION_ERROR"),
        (AccountLocked, 423, "ACCOUNT_LOCKED"),
        (ServiceUnavailable, 503, "SERVICE_UNAVAILABLE"),
        (ApiError, 500, "INTERNAL_ERROR"),
    ],
)
def test_api_errors_map_to_status_and_code(
    app: Flask, client: FlaskClient, error_class: type[ApiError], status: int, code: str
) -> None:
    def view() -> ResponseReturnValue:
        raise error_class

    _add_route(app, view)

    got_status, error = _error(client)

    assert got_status == status
    assert error["code"] == code
    assert error["message"] == error_class.default_message
    assert "details" not in error


def test_custom_message_details_and_extra(app: Flask, client: FlaskClient) -> None:
    def view() -> ResponseReturnValue:
        raise AccountLocked("Locked.", extra={"retry_after_seconds": 840})

    _add_route(app, view)

    status, error = _error(client)

    assert status == 423
    assert error == {"code": "ACCOUNT_LOCKED", "message": "Locked.", "retry_after_seconds": 840}


class _SignupSchema(Schema):
    email = fields.Email(required=True)
    age = fields.Integer(required=True)


def test_extra_cannot_override_the_envelope_keys() -> None:
    with pytest.raises(ValueError, match="code"):
        AccountLocked(extra={"code": "OK"})


def test_client_error_without_own_code_keeps_its_status(app: Flask, client: FlaskClient) -> None:
    def view() -> ResponseReturnValue:
        abort(429)

    _add_route(app, view)

    status, error = _error(client)

    assert status == 429
    assert error["code"] == "BAD_REQUEST"


def test_marshmallow_validation_error_gives_422_with_details(app: Flask, client: FlaskClient) -> None:
    def view() -> ResponseReturnValue:
        _SignupSchema().load({"email": "not-an-email"})
        return {"unreachable": True}

    _add_route(app, view)

    status, error = _error(client)

    assert status == 422
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"] == {"email": ["Not a valid email address."], "age": ["Missing data for required field."]}


def test_validation_details_flattens_nested_and_schema_errors() -> None:
    messages = {"steps": {0: {"title": ["Required."]}}, "_schema": ["Bad combination."], "tags": ["Too many."]}

    assert validation_details(messages) == {
        "steps.0.title": ["Required."],
        "_schema": ["Bad combination."],
        "tags": ["Too many."],
    }
    assert validation_details(["Whole body is wrong."]) == {"_schema": ["Whole body is wrong."]}


def test_malformed_json_gives_bad_request(app: Flask, client: FlaskClient) -> None:
    from flask import request

    def view() -> ResponseReturnValue:
        return {"body": request.get_json()}

    _add_route(app, view, ["POST"])

    response = client.post("/api/_test", data="{not json", content_type="application/json")

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "BAD_REQUEST"


def test_too_large_body_gives_413(app: Flask, client: FlaskClient) -> None:
    from flask import request

    def view() -> ResponseReturnValue:
        return {"size": len(request.get_data())}

    _add_route(app, view, ["POST"])

    response = client.post("/api/_test", data=b"x" * (app.config["MAX_CONTENT_LENGTH"] + 1))

    assert response.status_code == 413
    assert response.get_json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_redis_outage_gives_503_without_internals(app: Flask, client: FlaskClient) -> None:
    def view() -> ResponseReturnValue:
        raise RedisConnectionError(SECRET_DETAIL)

    _add_route(app, view)

    response = client.get("/api/_test")

    assert response.status_code == 503
    assert response.get_json()["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert SECRET_DETAIL not in response.get_data(as_text=True)


def test_database_outage_gives_503(app: Flask, client: FlaskClient) -> None:
    def view() -> ResponseReturnValue:
        raise OperationalError("SELECT 1", {}, Exception(SECRET_DETAIL))

    _add_route(app, view)

    response = client.get("/api/_test")

    assert response.status_code == 503
    assert SECRET_DETAIL not in response.get_data(as_text=True)


def test_unexpected_exception_gives_generic_500_and_is_logged(
    app: Flask, client: FlaskClient, caplog: pytest.LogCaptureFixture
) -> None:
    def view() -> ResponseReturnValue:
        raise RuntimeError(SECRET_DETAIL)

    _add_route(app, view)

    response = client.get("/api/_test")

    assert response.status_code == 500
    assert response.get_json() == {"error": {"code": "INTERNAL_ERROR", "message": "Unexpected error."}}
    assert SECRET_DETAIL not in response.get_data(as_text=True)
    assert SECRET_DETAIL in caplog.text


def test_missing_token_gives_401_envelope(app: Flask, client: FlaskClient) -> None:
    @jwt_required()  # type: ignore[untyped-decorator]  # flask-jwt-extended's decorator is untyped
    def view() -> ResponseReturnValue:
        return {"ok": True}

    _add_route(app, view)

    status, error = _error(client)

    assert status == 401
    assert error["code"] == "UNAUTHORIZED"


def test_invalid_token_gives_401_envelope(app: Flask, client: FlaskClient) -> None:
    @jwt_required()  # type: ignore[untyped-decorator]  # flask-jwt-extended's decorator is untyped
    def view() -> ResponseReturnValue:
        return {"ok": True}

    _add_route(app, view)

    response = client.get("/api/_test", headers={"Authorization": "Bearer not.a.token"})

    assert response.status_code == 401
    assert response.get_json()["error"]["code"] == "UNAUTHORIZED"


def test_error_codes_match_conventions() -> None:
    assert {code.value for code in ErrorCode} == {
        "BAD_REQUEST",
        "UNAUTHORIZED",
        "FORBIDDEN",
        "NOT_FOUND",
        "METHOD_NOT_ALLOWED",
        "CONFLICT",
        "PAYLOAD_TOO_LARGE",
        "UNSUPPORTED_MEDIA_TYPE",
        "VALIDATION_ERROR",
        "ACCOUNT_LOCKED",
        "INTERNAL_ERROR",
        "SERVICE_UNAVAILABLE",
    }


@pytest.mark.parametrize("error_class", [ReadOnlyError, ResponseError, AuthenticationError, RedisError])
def test_every_redis_error_gives_503(app: Flask, client: FlaskClient, error_class: type[RedisError]) -> None:
    def view() -> ResponseReturnValue:
        raise error_class(SECRET_DETAIL)

    _add_route(app, view)

    response = client.get("/api/_test")

    assert response.status_code == 503
    assert response.get_json()["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert SECRET_DETAIL not in response.get_data(as_text=True)
