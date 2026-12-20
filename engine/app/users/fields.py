"""Marshmallow fields and validators for the user data rules in ``docs/contracts/api/auth.md`` (REQ-69)."""

import re
import unicodedata
from typing import Any, Final

from marshmallow import ValidationError, fields

# Control (Cc), unpaired surrogate (Cs), invisible format such as zero-width or right-to-left override (Cf) and
# line/paragraph separators (Zl, Zp): they break logs, headers, PDF text and the database encoding.
FORBIDDEN_CATEGORIES: Final = frozenset({"Cc", "Cs", "Cf", "Zl", "Zp"})
# ASCII only: the database lower() and Python .lower() agree only for ASCII (contract: email rules).
_EMAIL_ATOM: Final = r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+"
_DOMAIN_LABEL: Final = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_EMAIL_PATTERN: Final = re.compile(
    rf"{_EMAIL_ATOM}(?:\.{_EMAIL_ATOM})*"  # no leading, trailing or doubled dot
    rf"@(?:{_DOMAIN_LABEL}\.)+[A-Za-z]{{2,63}}"  # the last label (TLD) is letters only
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
        email = super()._deserialize(value, attr, data, **kwargs)
        # ASCII is checked before lower(): the Kelvin sign U+212A lower-cases to the ASCII "k".
        if not email.isascii() or len(email) > EMAIL_MAX_LENGTH:
            raise ValidationError("Not a valid email address.")
        email = email.lower()
        local_part = email.partition("@")[0]
        if len(local_part) > EMAIL_LOCAL_MAX_LENGTH or _EMAIL_PATTERN.fullmatch(email) is None:
            raise ValidationError("Not a valid email address.")
        return email


def no_control_characters(value: str) -> None:
    """Reject control, surrogate, invisible format and separator characters (see ``FORBIDDEN_CATEGORIES``)."""
    if any(unicodedata.category(character) in FORBIDDEN_CATEGORIES for character in value):
        raise ValidationError("Control characters are not allowed.")
