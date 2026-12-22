"""SmtpMailSender against a fake smtplib: TLS modes, login, and the two kinds of failure."""

import smtplib
from dataclasses import replace
from email.message import EmailMessage
from typing import Any, ClassVar

import pytest

from app.config import MailSettings
from app.email.sender import MailDeliveryError, MailRejectedError, SmtpMailSender, build_sender
from tests.email.conftest import MAIL

RECIPIENT = "private.person@example.com"


class FakeConnection:
    """Records what the sender does with the connection."""

    instances: ClassVar[list["FakeConnection"]] = []
    fail_with: ClassVar[Exception | None] = None

    def __init__(self, host: str, port: int, **kwargs: Any) -> None:
        self.host, self.port, self.kwargs = host, port, kwargs
        self.calls: list[str] = []
        self.login_args: tuple[str, str] | None = None
        self.sent: EmailMessage | None = None
        FakeConnection.instances.append(self)

    def __enter__(self) -> "FakeConnection":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.calls.append("quit")

    def starttls(self, **_kwargs: Any) -> None:
        self.calls.append("starttls")

    def login(self, username: str, password: str) -> None:
        self.calls.append("login")
        self.login_args = (username, password)

    def send_message(self, message: EmailMessage) -> None:
        if FakeConnection.fail_with is not None:
            raise FakeConnection.fail_with
        self.calls.append("send")
        self.sent = message


class FakeSslConnection(FakeConnection):
    pass


@pytest.fixture(autouse=True)
def fake_smtp(monkeypatch: pytest.MonkeyPatch) -> type[FakeConnection]:
    FakeConnection.instances = []
    FakeConnection.fail_with = None
    monkeypatch.setattr(smtplib, "SMTP", FakeConnection)
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSslConnection)
    return FakeConnection


def _message() -> EmailMessage:
    message = EmailMessage()
    message["To"] = RECIPIENT
    message["Subject"] = "Test"
    message.set_content("Telo")
    return message


def _send(settings: MailSettings = MAIL) -> FakeConnection:
    SmtpMailSender(settings).send(_message())
    (connection,) = FakeConnection.instances
    return connection


def test_starttls_then_login_then_send_then_close() -> None:
    connection = _send()

    assert type(connection) is FakeConnection
    assert (connection.host, connection.port) == ("smtp.example.com", 2525)
    assert connection.kwargs == {"timeout": 10}
    assert connection.calls == ["starttls", "login", "send", "quit"]
    assert connection.login_args == ("mailer", "mail-secret")
    assert connection.sent is not None
    assert connection.sent["To"] == RECIPIENT


def test_ssl_mode_opens_an_ssl_connection_and_does_not_start_tls() -> None:
    connection = _send(replace(MAIL, security="ssl", port=465))

    assert isinstance(connection, FakeSslConnection)
    assert connection.calls == ["login", "send", "quit"]
    assert connection.kwargs["timeout"] == 10
    assert connection.kwargs["context"] is not None


def test_no_security_and_no_username_sends_without_either() -> None:
    connection = _send(replace(MAIL, security="none", username="", password=""))

    assert connection.calls == ["send", "quit"]


def test_the_connection_is_closed_when_sending_fails() -> None:
    FakeConnection.fail_with = smtplib.SMTPServerDisconnected("gone")

    with pytest.raises(MailDeliveryError):
        SmtpMailSender(MAIL).send(_message())

    assert FakeConnection.instances[0].calls[-1] == "quit"


@pytest.mark.parametrize(
    "error",
    [
        smtplib.SMTPServerDisconnected(f"lost {RECIPIENT}"),
        smtplib.SMTPResponseException(451, f"try later {RECIPIENT}"),
        TimeoutError(f"timed out sending to {RECIPIENT}"),
        ConnectionRefusedError(f"refused {RECIPIENT}"),
    ],
)
def test_a_transient_failure_is_retried_and_leaks_nothing(error: Exception) -> None:
    FakeConnection.fail_with = error

    with pytest.raises(MailDeliveryError) as raised:
        SmtpMailSender(MAIL).send(_message())

    problem = raised.value
    assert type(problem) is MailDeliveryError  # not the "refused for good" subclass
    assert RECIPIENT not in str(problem)
    assert problem.__cause__ is None
    assert problem.__suppress_context__


@pytest.mark.parametrize(
    "error",
    [
        smtplib.SMTPRecipientsRefused({RECIPIENT: (550, b"no such user")}),
        smtplib.SMTPResponseException(554, f"rejected {RECIPIENT}"),
        smtplib.SMTPAuthenticationError(535, b"bad login"),  # wrong credentials: a retry in a minute cannot fix it
    ],
)
def test_a_permanent_refusal_is_not_retried(error: Exception) -> None:
    FakeConnection.fail_with = error

    with pytest.raises(MailRejectedError) as raised:
        SmtpMailSender(MAIL).send(_message())

    assert RECIPIENT not in str(raised.value)


def test_a_rejection_is_still_a_delivery_error() -> None:
    assert issubclass(MailRejectedError, MailDeliveryError)


def test_build_sender_returns_the_smtp_sender() -> None:
    assert isinstance(build_sender(MAIL), SmtpMailSender)
