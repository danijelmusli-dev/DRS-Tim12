"""Marshmallow schemas of the users module: registration input and the public user object (api/auth.md)."""

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, Final

from marshmallow import EXCLUDE, RAISE, Schema, ValidationError, fields, post_load, validate, validates_schema

from app.auth.types import ROLES
from app.users.fields import EmailField, TrimmedString, no_control_characters
from app.users.models import GENDERS, REQUEST_STATUSES, RoleRequest, User

NAME_MAX_LENGTH: Final = 50
COUNTRY_MAX_LENGTH: Final = 100
STREET_MAX_LENGTH: Final = 150
STREET_NUMBER_MAX_LENGTH: Final = 20
PASSWORD_MIN_LENGTH: Final = 8
PASSWORD_MAX_LENGTH: Final = 128
EARLIEST_BIRTH_DATE: Final = date(1900, 1, 1)
TIMESTAMP_FORMAT: Final = "%Y-%m-%dT%H:%M:%SZ"
BIRTH_DATE_PATTERN: Final = re.compile(r"\d{4}-\d{2}-\d{2}")  # date.fromisoformat also takes 19940517
REJECTION_REASON_MAX_LENGTH: Final = 500
SEARCH_MAX_LENGTH: Final = 100
ALL_STATUSES: Final = "all"
DEFAULT_REQUEST_STATUS: Final = "pending"


@dataclass(frozen=True, slots=True)
class NewUser:
    """Validated registration data. ``password`` is the plain password; hash it before storing."""

    first_name: str
    last_name: str
    email: str
    password: str = field(repr=False)  # never in a log line or an assertion diff
    birth_date: date
    gender: str
    country: str
    street: str
    street_number: str


@dataclass(frozen=True, slots=True)
class ProfileUpdate:
    """Validated ``PATCH /api/users/me`` data: the changed profile fields and, for a password change, both passwords."""

    changes: dict[str, Any]
    current_password: str | None = field(default=None, repr=False)
    new_password: str | None = field(default=None, repr=False)


def _text(max_length: int) -> list[Any]:
    return [validate.Length(min=1, max=max_length), no_control_characters]


def _validate_password(password: str) -> None:
    no_control_characters(password)
    if not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
        raise ValidationError(f"Must be {PASSWORD_MIN_LENGTH} to {PASSWORD_MAX_LENGTH} characters long.")
    if not any(character.isalpha() for character in password):
        raise ValidationError("Must contain at least one letter.")
    if not any(character.isdecimal() for character in password):
        raise ValidationError("Must contain at least one digit.")


def _validate_birth_date(birth_date: date) -> None:
    if birth_date < EARLIEST_BIRTH_DATE:
        raise ValidationError(f"Must not be before {EARLIEST_BIRTH_DATE.isoformat()}.")
    if birth_date > datetime.now(UTC).date():
        raise ValidationError("Must not be in the future.")


def _iso_date(value: Any) -> date:
    if not isinstance(value, str) or BIRTH_DATE_PATTERN.fullmatch(value) is None:
        raise ValidationError("Not a valid date. Use YYYY-MM-DD.")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValidationError("Not a valid date. Use YYYY-MM-DD.") from None


class _UserFieldsSchema(Schema):
    """The user fields and their rules, shared by registration and the profile update. Unknown fields are rejected."""

    class Meta:
        unknown = RAISE

    first_name = TrimmedString(required=True, validate=_text(NAME_MAX_LENGTH))
    last_name = TrimmedString(required=True, validate=_text(NAME_MAX_LENGTH))
    email = EmailField(required=True)
    password = fields.String(required=True, validate=_validate_password)
    birth_date = fields.Function(deserialize=_iso_date, required=True, validate=_validate_birth_date)
    gender = fields.String(required=True, validate=validate.OneOf(GENDERS))
    country = TrimmedString(required=True, validate=_text(COUNTRY_MAX_LENGTH))
    street = TrimmedString(required=True, validate=_text(STREET_MAX_LENGTH))
    street_number = TrimmedString(required=True, validate=_text(STREET_NUMBER_MAX_LENGTH))


class RegistrationSchema(_UserFieldsSchema):
    """Body of ``POST /api/auth/register``. Every field is required; ``role`` is an unknown field."""

    @post_load
    def to_new_user(self, data: dict[str, Any], **_kwargs: Any) -> NewUser:
        return NewUser(**data)


class ProfileUpdateSchema(_UserFieldsSchema):
    """Body of ``PATCH /api/users/me``: any subset of the user fields (``password`` is the new password).

    ``current_password`` proves who is asking when the password or the email changes; the service checks it. Its
    rules are those of the login form (present, not absurdly long), not the strength rules of a new password.
    """

    current_password = fields.String(validate=[validate.Length(min=1, max=PASSWORD_MAX_LENGTH), no_control_characters])

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(partial=True, **kwargs)

    @validates_schema
    def passwords_come_in_a_pair(self, data: dict[str, Any], **_kwargs: Any) -> None:
        if "password" in data and "current_password" not in data:
            raise ValidationError("Required to change the password.", "current_password")

    @post_load
    def to_profile_update(self, data: dict[str, Any], **_kwargs: Any) -> ProfileUpdate:
        return ProfileUpdate(
            current_password=data.pop("current_password", None),
            new_password=data.pop("password", None),
            changes=data,
        )


def format_timestamp(moment: datetime) -> str:
    """A database timestamp as the API writes it: ISO 8601 in UTC, whole seconds, ``Z`` suffix."""
    return moment.astimezone(UTC).strftime(TIMESTAMP_FORMAT)


def _timestamp(user: User) -> str:
    return format_timestamp(user.created_at)


class UserSchema(Schema):
    """The user object of the API. It never contains ``password_hash``."""

    id = fields.Integer()
    first_name = fields.String()
    last_name = fields.String()
    email = fields.String()
    birth_date = fields.Date(format="iso")
    gender = fields.String()
    country = fields.String()
    street = fields.String()
    street_number = fields.String()
    role = fields.String()
    avatar_url = fields.String(allow_none=True)
    created_at = fields.Function(serialize=_timestamp)


def _reviewed_at(request: RoleRequest) -> str | None:
    return None if request.reviewed_at is None else format_timestamp(request.reviewed_at)


def _created_at(request: RoleRequest) -> str:
    return format_timestamp(request.created_at)


class RoleRequestSchema(Schema):
    """The author request object of ``api/users.md``, as its requester sees it."""

    id = fields.Integer()
    status = fields.String()
    rejection_reason = fields.String(allow_none=True)
    created_at = fields.Function(serialize=_created_at)
    reviewed_at = fields.Function(serialize=_reviewed_at)


class RequesterSchema(Schema):
    """The requester inside the admin view of an author request."""

    id = fields.Integer()
    first_name = fields.String()
    last_name = fields.String()
    email = fields.String()


class AdminRoleRequestSchema(RoleRequestSchema):
    """The admin view: adds the requester and the id of the admin who decided (``null`` while pending)."""

    user = fields.Nested(RequesterSchema)
    reviewed_by = fields.Integer(allow_none=True)


class RejectionSchema(Schema):
    """Body of ``POST /api/admin/role-requests/{id}/reject``: the reason is required (REQ-17)."""

    class Meta:
        unknown = RAISE

    reason = TrimmedString(
        required=True, validate=[validate.Length(min=1, max=REJECTION_REASON_MAX_LENGTH), no_control_characters]
    )

    @post_load
    def to_reason(self, data: dict[str, Any], **_kwargs: Any) -> str:
        reason: str = data["reason"]
        return reason


@dataclass(frozen=True, slots=True)
class UserFilter:
    """Filters of the admin user list; ``None`` means no filter."""

    role: str | None = None
    search: str | None = None


class UserListQuerySchema(Schema):
    """``role`` and ``q`` of ``GET /api/users``. Pagination and ``sort`` are read by the shared helpers."""

    class Meta:
        unknown = EXCLUDE

    role = fields.String(validate=validate.OneOf(ROLES))
    q = TrimmedString(validate=[validate.Length(max=SEARCH_MAX_LENGTH), no_control_characters])

    @post_load
    def to_filter(self, data: dict[str, Any], **_kwargs: Any) -> UserFilter:
        return UserFilter(role=data.get("role"), search=data.get("q") or None)  # a blank ``q`` is no filter


class RoleRequestListQuerySchema(Schema):
    """``status`` of ``GET /api/admin/role-requests``: one status or ``all`` (default ``pending``)."""

    class Meta:
        unknown = EXCLUDE

    status = fields.String(
        load_default=DEFAULT_REQUEST_STATUS, validate=validate.OneOf((*REQUEST_STATUSES, ALL_STATUSES))
    )

    @post_load
    def to_status(self, data: dict[str, Any], **_kwargs: Any) -> str:
        status: str = data["status"]
        return status
