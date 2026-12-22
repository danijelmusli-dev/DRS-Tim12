"""Fixtures for the email tests: an app with SMTP switched on, a fake sender, and trails with comments."""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from email.message import EmailMessage

import pytest
from flask import Flask

from app.config import MailSettings
from app.email.sender import MailDeliveryError
from app.extensions import db
from app.factory import SETTINGS_KEY, get_settings
from app.social.models import Comment
from app.trails.models import Massif, Trail
from app.users.models import User
from tests.auth.conftest import make_user  # noqa: F401
from tests.c1_fixtures import users_db  # noqa: F401
from tests.trails.conftest import trails_db  # noqa: F401

MAIL = MailSettings(
    host="smtp.example.com",
    port=2525,
    username="mailer",
    password="mail-secret",
    sender="noreply@example.com",
    security="starttls",
    timeout_s=10,
)
TRAIL_FIELDS = {
    "trail_type": "summit",
    "length_km": 14.2,
    "ascent_m": 980,
    "peak_elevation_m": 2169,
    "peak_lat": 43.3953,
    "peak_lon": 22.6783,
    "season": "summer",
    "start_time_of_day": "early_morning",
    "duration_min": 360,
    "difficulty": "hard",
    "group_size": 4,
    "equipment": "Cipele",
}


@dataclass
class FakeSender:
    """Stands in for the SMTP connection: keeps what was sent, or fails when ``error`` is set."""

    sent: list[EmailMessage] = field(default_factory=list)
    error: Exception | None = None

    def send(self, message: EmailMessage) -> None:
        if self.error is not None:
            raise self.error
        self.sent.append(message)

    def fail_temporarily(self) -> None:
        self.error = MailDeliveryError("SMTP delivery failed: TimeoutError")


@pytest.fixture
def mail_app(trails_db: Flask) -> Flask:  # noqa: F811
    """The integration app with SMTP configured, as if ``SMTP_HOST`` were set."""
    settings = get_settings(trails_db)
    trails_db.config[SETTINGS_KEY] = replace(settings, mail=MAIL)
    trails_db.config["MAIL_ENABLED"] = True
    return trails_db


@pytest.fixture
def sender(mail_app: Flask, monkeypatch: pytest.MonkeyPatch) -> FakeSender:
    fake = FakeSender()
    monkeypatch.setattr("app.email.jobs.build_sender", lambda mail: fake)
    return fake


@pytest.fixture
def make_comment(mail_app: Flask) -> Callable[[User, User], int]:
    """``make_comment(trail_author, commenter)`` stores a trail by the first user with a comment by the second."""

    def make(trail_author: User, commenter: User) -> int:
        massif = db.session.scalar(db.select(Massif).limit(1))
        assert massif is not None
        trail = Trail(author_id=trail_author.id, massif_id=massif.id, name="Uspon na Midžor", **TRAIL_FIELDS)
        db.session.add(trail)
        db.session.flush()
        comment = Comment(
            user_id=commenter.id, trail_id=trail.id, title="Lep pogled", text="Preporuka za ceo grebeni deo."
        )
        db.session.add(comment)
        db.session.commit()
        return comment.id

    return make
