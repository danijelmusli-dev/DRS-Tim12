"""Marshmallow schemas of the users module: registration input and the public user object (api/auth.md)."""

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, Final

from marshmallow import RAISE, Schema, ValidationError, fields, post_load, validate

from app.users.fields import EmailField, TrimmedString, no_control_characters
from app.users.models import GENDERS, User

NAME_MAX_LENGTH: Final = 50
COUNTRY_MAX_LENGTH: Final = 100
STREET_MAX_LENGTH: Final = 150
STREET_NUMBER_MAX_LENGTH: Final = 20
PASSWORD_MIN_LENGTH: Final = 8
PASSWORD_MAX_LENGTH: Final = 128
EARLIEST_BIRTH_DATE: Final = date(1900, 1, 1)
TIMESTAMP_FORMAT: Final = "%Y-%m-%dT%H:%M:%SZ"
BIRTH_DATE_PATTERN: Final = re.compile(r"\d{4}-\d{2}-\d{2}")  # date.fromisoformat also takes 19940517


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


class RegistrationSchema(Schema):
    """Body of ``POST /api/auth/register``. Unknown fields (including ``role``) are rejected."""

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

    @post_load
    def to_new_user(self, data: dict[str, Any], **_kwargs: Any) -> NewUser:
        return NewUser(**data)


def _timestamp(user: User) -> str:
    return user.created_at.astimezone(UTC).strftime(TIMESTAMP_FORMAT)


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
