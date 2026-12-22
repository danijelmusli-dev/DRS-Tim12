"""Error envelope and handlers (conventions.md §2, §3).

Every error leaves the API as ``{"error": {"code", "message", "details"?}}``. Messages are generic: stack traces, SQL
and exception text go only to the server log (CLAUDE.md §7). Raise an ``ApiError`` subclass from a route or service;
the handlers here turn it into the response.
"""

import logging
from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import Any, ClassVar

from flask import Flask, Response, jsonify
from marshmallow import ValidationError
from redis.exceptions import RedisError
from sqlalchemy.exc import OperationalError
from werkzeug import exceptions as werkzeug_exceptions
from werkzeug.exceptions import HTTPException

from app.extensions import db, jwt

logger = logging.getLogger(__name__)

ErrorDetails = Mapping[str, Sequence[str]]
RESERVED_ERROR_KEYS = frozenset({"code", "message", "details"})


class ErrorCode(StrEnum):
    BAD_REQUEST = "BAD_REQUEST"
    UNAUTHORIZED = "UNAUTHORIZED"
    FORBIDDEN = "FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"
    CONFLICT = "CONFLICT"
    PAYLOAD_TOO_LARGE = "PAYLOAD_TOO_LARGE"
    UNSUPPORTED_MEDIA_TYPE = "UNSUPPORTED_MEDIA_TYPE"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    ACCOUNT_LOCKED = "ACCOUNT_LOCKED"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"


class ApiError(Exception):
    """Base of every error a route may return on purpose. Subclasses fix the HTTP status and the code."""

    status: ClassVar[int] = 500
    code: ClassVar[ErrorCode] = ErrorCode.INTERNAL_ERROR
    default_message: ClassVar[str] = "Unexpected error."

    def __init__(
        self,
        message: str | None = None,
        *,
        details: ErrorDetails | None = None,
        extra: Mapping[str, Any] | None = None,
    ) -> None:
        """
        Args:
            message: human readable summary; must not contain internals. Defaults to the class message.
            details: field -> list of messages (only for validation errors, conventions §2).
            extra: additional keys of the error object documented in a module contract,
                e.g. ``{"retry_after_seconds": 840}`` for ``ACCOUNT_LOCKED``.
        """
        reserved = RESERVED_ERROR_KEYS.intersection(extra or {})
        if reserved:
            raise ValueError(f"extra must not override {', '.join(sorted(reserved))}")
        self.message = message or self.default_message
        self.details = details
        self.extra = dict(extra or {})
        super().__init__(self.message)


class BadRequest(ApiError):
    status = 400
    code = ErrorCode.BAD_REQUEST
    default_message = "The request is malformed."


class Unauthorized(ApiError):
    status = 401
    code = ErrorCode.UNAUTHORIZED
    default_message = "Authentication required."


class Forbidden(ApiError):
    status = 403
    code = ErrorCode.FORBIDDEN
    default_message = "You do not have permission to do this."


class NotFound(ApiError):
    status = 404
    code = ErrorCode.NOT_FOUND
    default_message = "The resource was not found."


class MethodNotAllowed(ApiError):
    status = 405
    code = ErrorCode.METHOD_NOT_ALLOWED
    default_message = "This method is not allowed for this URL."


class Conflict(ApiError):
    status = 409
    code = ErrorCode.CONFLICT
    default_message = "The request conflicts with existing data."


class PayloadTooLarge(ApiError):
    status = 413
    code = ErrorCode.PAYLOAD_TOO_LARGE
    default_message = "The request body is too large."


class UnsupportedMediaType(ApiError):
    status = 415
    code = ErrorCode.UNSUPPORTED_MEDIA_TYPE
    default_message = "The file type is not supported."


class ValidationFailed(ApiError):
    status = 422
    code = ErrorCode.VALIDATION_ERROR
    default_message = "Some fields are invalid."


class AccountLocked(ApiError):
    status = 423
    code = ErrorCode.ACCOUNT_LOCKED
    default_message = "Too many failed attempts. Try again later."


class ServiceUnavailable(ApiError):
    status = 503
    code = ErrorCode.SERVICE_UNAVAILABLE
    default_message = "The service is temporarily unavailable. Try again later."


# Werkzeug's own errors (unknown route, wrong method, body too large, malformed JSON...) by HTTP status.
_HTTP_ERRORS: dict[int, type[ApiError]] = {
    400: BadRequest,
    401: Unauthorized,
    403: Forbidden,
    404: NotFound,
    405: MethodNotAllowed,
    409: Conflict,
    413: PayloadTooLarge,
    415: UnsupportedMediaType,
    422: ValidationFailed,
    503: ServiceUnavailable,
}


def error_response(error: ApiError) -> tuple[Response, int]:
    """The JSON envelope for ``error`` with its HTTP status."""
    body: dict[str, Any] = {"code": error.code.value, "message": error.message}
    if error.details is not None:
        body["details"] = {field: list(messages) for field, messages in error.details.items()}
    body.update(error.extra)
    return jsonify({"error": body}), error.status


def validation_details(messages: Any) -> dict[str, list[str]]:
    """Flatten Marshmallow's ``ValidationError.messages`` to field -> list of messages.

    Nested fields become dotted paths (``steps.0.title``); schema-level errors go under ``_schema``.
    """
    details: dict[str, list[str]] = {}

    def walk(prefix: str, value: Any) -> None:
        if isinstance(value, Mapping):
            for key, nested in value.items():
                walk(f"{prefix}.{key}" if prefix else str(key), nested)
        elif isinstance(value, list | tuple) and all(isinstance(item, str) for item in value):
            details.setdefault(prefix or "_schema", []).extend(value)
        elif isinstance(value, list | tuple):
            for index, nested in enumerate(value):
                walk(f"{prefix}.{index}" if prefix else str(index), nested)
        else:
            details.setdefault(prefix or "_schema", []).append(str(value))

    walk("", messages)
    return details


def _from_http_exception(error: HTTPException) -> tuple[Response, int]:
    status = error.code or 500
    api_error_class = _HTTP_ERRORS.get(status)
    if api_error_class is None:
        if status >= 500:
            logger.error("Unhandled HTTP %s: %s", status, error.description)
            return error_response(ApiError())
        # A client error without its own code in conventions §3 keeps its real status (e.g. 429) as BAD_REQUEST.
        response, _ = error_response(BadRequest())
        return response, status
    response, response_status = error_response(api_error_class())
    if isinstance(error, werkzeug_exceptions.MethodNotAllowed) and error.valid_methods:
        response.headers["Allow"] = ", ".join(sorted(error.valid_methods))
    return response, response_status


def register_error_handlers(app: Flask) -> None:
    """Install the handlers that produce the error envelope for every failure path."""

    @app.errorhandler(ApiError)
    def handle_api_error(error: ApiError) -> tuple[Response, int]:
        return error_response(error)

    @app.errorhandler(ValidationError)
    def handle_validation_error(error: ValidationError) -> tuple[Response, int]:
        return error_response(ValidationFailed(details=validation_details(error.messages)))

    @app.errorhandler(HTTPException)
    def handle_http_exception(error: HTTPException) -> tuple[Response, int]:
        return _from_http_exception(error)

    # Every Redis error, not only connection and timeout (read-only replica during failover, auth, NOSCRIPT...):
    # login, logout and token checks depend on Redis and must fail closed with 503 (MSG-010).
    @app.errorhandler(RedisError)
    def handle_redis_down(error: RedisError) -> tuple[Response, int]:
        logger.error("Redis unavailable: %s", error)
        return error_response(ServiceUnavailable())

    @app.errorhandler(OperationalError)
    def handle_database_down(error: OperationalError) -> tuple[Response, int]:
        db.session.rollback()
        logger.error("Database unavailable: %s", error.orig)
        return error_response(ServiceUnavailable())

    @app.errorhandler(Exception)
    def handle_unexpected(error: Exception) -> tuple[Response, int]:
        db.session.rollback()
        logger.exception("Unhandled exception", exc_info=error)
        return error_response(ApiError())

    _register_jwt_handlers()


def _register_jwt_handlers() -> None:
    """Default 401 responses for Flask-JWT-Extended in the envelope. C1 may refine messages in ``auth/``."""

    def unauthorized(*_args: Any) -> tuple[Response, int]:
        return error_response(Unauthorized())

    jwt.unauthorized_loader(unauthorized)
    jwt.invalid_token_loader(unauthorized)
    jwt.expired_token_loader(unauthorized)
    jwt.revoked_token_loader(unauthorized)
    jwt.needs_fresh_token_loader(unauthorized)
    jwt.user_lookup_error_loader(unauthorized)
