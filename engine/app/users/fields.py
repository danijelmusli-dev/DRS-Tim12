"""Marshmallow fields and validators for the user data rules in ``docs/contracts/api/auth.md`` (REQ-69)."""

import re
import unicodedata
from typing import Any, Final

from marshmallow import ValidationError, fields

CONTROL_CATEGORY: Final = "Cc"
# ASCII only: the database lower() and Python .lower() agree only for ASCII (contract: email rules).
_EMAIL_PATTERN: Final = re.compile(
    r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+"
    r"@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+"
)
EMAIL_MAX_LENGTH: Final = 254
EMAIL_LOCAL_MAX_LENGTH: Final = 64


class TrimmedString(fields.String):
    """A string without leading and trailing whitespace; length rules then apply to the trimmed value."""

    def _deserialize(self, value: Any, attr: str | None, data: Any, **kwargs: Any) -> str:
        return super()._deserialize(value, attr, data, **kwargs).strip()


class EmailField(TrimmedString):
    """A trimmed, lower-case, ASCII-only email address."""

    def _deserialize(self, value: Any, attr: str | None, data: Any, **kwargs: Any) -> str:
        email = super()._deserialize(value, attr, data, **kwargs).lower()
        if not email.isascii() or len(email) > EMAIL_MAX_LENGTH:
            raise ValidationError("Not a valid email address.")
        local_part = email.partition("@")[0]
        if len(local_part) > EMAIL_LOCAL_MAX_LENGTH or _EMAIL_PATTERN.fullmatch(email) is None:
            raise ValidationError("Not a valid email address.")
        return email


def no_control_characters(value: str) -> None:
    """Reject newlines, tabs and other control characters (they break logs, headers and PDF text)."""
    if any(unicodedata.category(character) == CONTROL_CATEGORY for character in value):
        raise ValidationError("Control characters are not allowed.")
