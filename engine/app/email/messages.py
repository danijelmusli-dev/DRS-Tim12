"""The text of every email the platform sends, and the ``EmailMessage`` around it.

Plain text only: a comment is user content, and without HTML there is nothing to escape. The wording follows the
client (Serbian).
"""

from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

from app.config import MailSettings

ROLE_APPROVED_SUBJECT = "Zahtev za ulogu autora je odobren"
ROLE_REJECTED_SUBJECT = "Zahtev za ulogu autora je odbijen"
PLATFORM_NAME = "Planinarske staze"


@dataclass(frozen=True, slots=True)
class EmailContent:
    subject: str
    body: str


def single_line(value: str) -> str:
    """Collapse every run of whitespace, line breaks included, so ``value`` is safe in the Subject header."""
    return " ".join(value.split())


def full_name(first_name: str, last_name: str) -> str:
    return single_line(f"{first_name} {last_name}")


def role_decision_content(*, first_name: str, approved: bool, reason: str | None) -> EmailContent:
    """The answer to an author request (REQ-18). A rejection carries the admin's reason."""
    greeting = f"Zdravo {single_line(first_name)},"
    if approved:
        body = (
            f"{greeting}\n\nAdministrator je odobrio tvoj zahtev: sada imaš ulogu autora "
            "i možeš da objavljuješ staze.\n"
        )
        return EmailContent(ROLE_APPROVED_SUBJECT, body)
    body = (
        f"{greeting}\n\nAdministrator je odbio tvoj zahtev za ulogu autora.\n\n"
        f"Razlog: {reason or 'nije naveden'}\n\nMožeš da pošalješ novi zahtev kada želiš.\n"
    )
    return EmailContent(ROLE_REJECTED_SUBJECT, body)


def comment_content(
    *, author_first_name: str, commenter_name: str, trail_name: str, comment_title: str, comment_text: str
) -> EmailContent:
    """The note to a trail's author about a new comment (REQ-53): who commented, on which trail, and the text."""
    trail = single_line(trail_name)
    commenter = single_line(commenter_name)
    body = (
        f"Zdravo {single_line(author_first_name)},\n\n"
        f"Korisnik {commenter} je ostavio komentar na tvojoj stazi „{trail}“.\n\n"
        f"Naslov: {single_line(comment_title)}\n\n{comment_text}\n"
    )
    return EmailContent(f"Novi komentar na stazi {trail}", body)


def build_message(settings: MailSettings, recipient: str, content: EmailContent) -> EmailMessage:
    message = EmailMessage()
    message["From"] = formataddr((PLATFORM_NAME, settings.sender))
    message["To"] = recipient
    message["Subject"] = content.subject
    message["Date"] = formatdate(localtime=False)
    message["Message-ID"] = make_msgid(domain=settings.sender.rpartition("@")[2])
    message["Auto-Submitted"] = "auto-generated"  # RFC 3834: no auto-replies, no vacation answers
    # Quoted-printable keeps every byte ASCII: a relay without 8BITMIME cannot damage the Serbian letters.
    message.set_content(content.body, cte="quoted-printable")
    return message
