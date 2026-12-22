"""The email texts and the message around them (REQ-18, REQ-53)."""

from email.message import EmailMessage

import pytest

from app.email.messages import (
    ROLE_APPROVED_SUBJECT,
    ROLE_REJECTED_SUBJECT,
    EmailContent,
    build_message,
    comment_content,
    full_name,
    role_decision_content,
    single_line,
)
from tests.email.conftest import MAIL


def test_single_line_collapses_every_kind_of_whitespace() -> None:
    assert single_line("  a \r\n b\t\tc\u2028d  ") == "a b c d"


def test_full_name_joins_and_cleans() -> None:
    assert full_name("Marko", "Marković") == "Marko Marković"
    assert full_name("Ana\n", " Petrović") == "Ana Petrović"


# ----- role decision -----


def test_an_approval_says_the_user_is_an_author_now() -> None:
    content = role_decision_content(first_name="Marko", approved=True, reason=None)

    assert content.subject == ROLE_APPROVED_SUBJECT
    assert content.body.startswith("Zdravo Marko,")
    assert "ulogu autora" in content.body
    assert "Razlog" not in content.body


def test_a_rejection_carries_the_reason() -> None:
    content = role_decision_content(first_name="Marko", approved=False, reason="Profil je nepotpun.")

    assert content.subject == ROLE_REJECTED_SUBJECT
    assert "Razlog: Profil je nepotpun." in content.body


def test_a_rejection_without_a_reason_still_reads_well() -> None:
    assert "Razlog: nije naveden" in role_decision_content(first_name="Ana", approved=False, reason=None).body


def test_the_greeting_cannot_break_into_another_line() -> None:
    body = role_decision_content(first_name="Ana\r\nBcc: x@example.com", approved=True, reason=None).body

    assert body.splitlines()[0] == "Zdravo Ana Bcc: x@example.com,"


# ----- comment -----


def _comment(**changes: str) -> EmailContent:
    values = {
        "author_first_name": "Ana",
        "commenter_name": "Marko Marković",
        "trail_name": "Uspon na Midžor",
        "comment_title": "Lep pogled",
        "comment_text": "Preporuka.\nIde se grebenom.",
    }
    return comment_content(**{**values, **changes})


def test_a_comment_mail_says_who_where_and_what() -> None:
    content = _comment()

    assert content.subject == "Novi komentar na stazi Uspon na Midžor"
    assert content.body.startswith("Zdravo Ana,")
    for part in ("Marko Marković", "Uspon na Midžor", "Lep pogled", "Preporuka.\nIde se grebenom."):
        assert part in content.body


@pytest.mark.parametrize("field", ["trail_name", "commenter_name", "comment_title", "author_first_name"])
def test_a_line_break_in_a_header_part_cannot_add_a_header(field: str) -> None:
    content = _comment(**{field: "x\r\nBcc: attacker@example.com"})

    assert "\n" not in content.subject
    assert "\r" not in content.subject
    assert "\nBcc:" not in content.body


# ----- the message -----


def test_build_message_sets_the_headers_and_the_text() -> None:
    message = build_message(MAIL, "ana@example.com", EmailContent("Naslov", "Telo\n"))

    assert isinstance(message, EmailMessage)
    assert message["To"] == "ana@example.com"
    assert message["Subject"] == "Naslov"
    assert "noreply@example.com" in message["From"]
    assert message.get_content_type() == "text/plain"
    assert message.get_content().strip() == "Telo"


def test_non_ascii_text_survives_encoding() -> None:
    message = build_message(MAIL, "ana@example.com", EmailContent("Zahtev je odobren šđčćž", "Čestitamo!\n"))

    assert message["Subject"] == "Zahtev je odobren šđčćž"
    assert message.get_content().strip() == "Čestitamo!"
    assert message["Content-Transfer-Encoding"] == "quoted-printable"
    assert message.as_bytes().isascii()  # a relay without 8BITMIME cannot damage the letters


def test_the_message_has_the_headers_mail_servers_expect() -> None:
    message = build_message(MAIL, "ana@example.com", EmailContent("Naslov", "Telo\n"))

    assert message["Date"]
    assert str(message["Message-ID"]).endswith("@example.com>")  # the sender's domain, not the worker's host name
    assert message["Auto-Submitted"] == "auto-generated"  # no auto-replies


def test_every_message_gets_its_own_message_id() -> None:
    first = build_message(MAIL, "ana@example.com", EmailContent("A", "a\n"))
    second = build_message(MAIL, "ana@example.com", EmailContent("A", "a\n"))

    assert first["Message-ID"] != second["Message-ID"]
