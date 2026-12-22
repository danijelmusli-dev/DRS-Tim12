"""Sending a prepared email through SMTP (decision O4). Callers depend on ``MailSender``, not on ``smtplib``."""

import logging
import smtplib
import ssl
from email.message import EmailMessage
from typing import Protocol

from app.config import MailSettings

logger = logging.getLogger(__name__)

SECURITY_SSL = "ssl"
SECURITY_STARTTLS = "starttls"


class MailDeliveryError(RuntimeError):
    """The mail could not be delivered now; the RQ job re-raises it, so it is retried (conventions §6).

    The message names only the kind of failure: the original error can carry the recipient address.
    """


class MailRejectedError(MailDeliveryError):
    """The server refused the message for good (bad recipient, policy). Retrying cannot help, so the job gives up."""


class MailSender(Protocol):
    def send(self, message: EmailMessage) -> None:
        """Deliver ``message``.

        Raises:
            MailRejectedError: refused permanently.
            MailDeliveryError: any other delivery failure (network, timeout, temporary refusal).
        """


class SmtpMailSender:
    """One short-lived SMTP connection per message; the connection never outlives the job."""

    def __init__(self, settings: MailSettings) -> None:
        self._settings = settings

    def send(self, message: EmailMessage) -> None:
        try:
            self._deliver(message)
        except smtplib.SMTPRecipientsRefused:
            raise MailRejectedError("SMTP server refused the recipient") from None
        except smtplib.SMTPResponseException as error:
            kind = f"SMTP server answered {error.smtp_code}"
            permanent = 500 <= error.smtp_code < 600
            raise (MailRejectedError if permanent else MailDeliveryError)(kind) from None
        except (smtplib.SMTPException, OSError) as error:
            # Not str(error): it can contain the recipient address (personal data) or the server's text.
            raise MailDeliveryError(f"SMTP delivery failed: {type(error).__name__}") from None

    def _deliver(self, message: EmailMessage) -> None:
        settings = self._settings
        context = ssl.create_default_context()
        if settings.security == SECURITY_SSL:
            connection: smtplib.SMTP = smtplib.SMTP_SSL(
                settings.host, settings.port, timeout=settings.timeout_s, context=context
            )
        else:
            connection = smtplib.SMTP(settings.host, settings.port, timeout=settings.timeout_s)
        with connection:
            if settings.security == SECURITY_STARTTLS:
                connection.starttls(context=context)
            if settings.username:
                connection.login(settings.username, settings.password)
            connection.send_message(message)


def build_sender(settings: MailSettings) -> MailSender:
    """The sender for ``settings``. Tests replace this function with one that returns a fake."""
    return SmtpMailSender(settings)
