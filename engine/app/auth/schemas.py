"""Marshmallow schema of the login request (api/auth.md)."""

from marshmallow import RAISE, Schema, fields, validate

from app.users.fields import EmailField, no_control_characters
from app.users.schemas import PASSWORD_MAX_LENGTH


class LoginSchema(Schema):
    """Body of ``POST /api/auth/login``.

    The password only has to be present and not absurdly long (the longest valid password is 128 characters), so no
    request makes the server hash a huge string. The strength rules apply when the password is chosen, not here.
    """

    class Meta:
        unknown = RAISE

    email = EmailField(required=True)
    password = fields.String(
        required=True, validate=[validate.Length(min=1, max=PASSWORD_MAX_LENGTH), no_control_characters]
    )
