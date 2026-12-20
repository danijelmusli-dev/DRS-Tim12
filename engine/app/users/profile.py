"""Profile services: edit my profile and my profile picture (REQ-20, REQ-21; docs/contracts/api/users.md).

Kept apart from ``app.users.services`` because it needs ``app.uploads``, which depends on the auth decorators, which
depend on ``app.users.services``.
"""

import logging
from typing import Final

from sqlalchemy.exc import IntegrityError
from werkzeug.datastructures import FileStorage

from app.auth import lockout
from app.auth.passwords import hash_password, verify_password
from app.common.errors import Conflict, Unauthorized, ValidationFailed
from app.extensions import db
from app.uploads.services import delete_image, upload_image
from app.users.models import User
from app.users.schemas import ProfileUpdate
from app.users.services import EMAIL_UNIQUE_CONSTRAINT, violated_constraint

logger = logging.getLogger(__name__)

WRONG_CURRENT_MESSAGE: Final = "The current password is wrong."
CURRENT_REQUIRED_MESSAGE: Final = "Required to change the email or the password."


def _discard_image(url: str) -> None:
    """Delete an image that nothing references. A failure is only logged: the user's change already stands."""
    try:
        delete_image(url)
    except Exception:
        logger.warning("Could not delete an unreferenced image", exc_info=True)


def _load_for_update(user_id: int) -> User:
    user: User | None = db.session.scalar(db.select(User).where(User.id == user_id).with_for_update())
    if user is None:  # deleted after the token was checked
        raise Unauthorized
    return user


def _check_current_password(user: User, current_password: str | None) -> None:
    """The password check of a sensitive change counts like a login attempt, so a stolen token cannot guess it.

    Raises:
        ValidationFailed: ``current_password`` is missing or wrong (422 on that field).
        AccountLocked: too many wrong passwords (the same counter and lock as the login, REQ-10).
    """
    if current_password is None:
        raise ValidationFailed(details={"current_password": [CURRENT_REQUIRED_MESSAGE]})
    attempt = lockout.count_attempt(user.email)
    if not verify_password(user.password_hash, current_password):
        if attempt >= lockout.LOGIN_MAX_FAILURES:
            raise lockout.lock(user.email)
        raise ValidationFailed(details={"current_password": [WRONG_CURRENT_MESSAGE]})
    lockout.clear_failures(user.email)


def update_profile(user_id: int, update: ProfileUpdate) -> tuple[User, bool]:
    """Apply a validated profile change and return the user and whether the password changed (REQ-20).

    Changing the password or the email needs the current password. The caller revokes the token of the request when the
    password changed.

    Raises:
        ValidationFailed: the current password is missing or wrong.
        AccountLocked: too many wrong current passwords.
        Conflict: the new email belongs to another account.
        Unauthorized: the user no longer exists.
    """
    user = _load_for_update(user_id)
    email_changes = "email" in update.changes and update.changes["email"] != user.email
    if email_changes or update.new_password is not None:
        _check_current_password(user, update.current_password)
    for name, value in update.changes.items():
        setattr(user, name, value)
    if update.new_password is not None:
        user.password_hash = hash_password(update.new_password)
    try:
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        if violated_constraint(error) != EMAIL_UNIQUE_CONSTRAINT:
            raise
        logger.info("Profile update refused: email already registered")
        raise Conflict("This email is already registered.") from None
    return user, update.new_password is not None


def set_avatar(user_id: int, file: FileStorage) -> User:
    """Store ``file`` as the profile picture and delete the previous one (REQ-21).

    The image is stored first, in its own transaction; only then the user row is locked and pointed at it, so two
    uploads at once leave exactly one image behind.

    Raises:
        ValidationFailed / PayloadTooLarge / UnsupportedMediaType: the file is not an acceptable image.
        Unauthorized: the user no longer exists.
    """
    new_url = upload_image(file, owner_id=user_id)
    try:
        user = _load_for_update(user_id)
        previous_url = user.avatar_url
        user.avatar_url = new_url
        db.session.commit()
    except Exception:
        db.session.rollback()
        _discard_image(new_url)  # the picture is not referenced by anything, do not leave it behind
        raise
    if previous_url is not None:
        _discard_image(previous_url)
    return user


def remove_avatar(user_id: int) -> None:
    """Remove the profile picture and delete its image. Idempotent: no picture is not an error."""
    user = _load_for_update(user_id)
    previous_url = user.avatar_url
    user.avatar_url = None
    db.session.commit()
    if previous_url is not None:
        _discard_image(previous_url)
