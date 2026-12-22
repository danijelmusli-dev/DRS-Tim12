"""SMTP settings: optional as a whole, strict once SMTP_HOST is set, and the password never shown."""

import pytest

from app.config import MAX_SMTP_TIMEOUT_S, ConfigError, MailSettings, load_settings

SMTP = {
    "SMTP_HOST": "smtp.example.com",
    "SMTP_FROM": "noreply@example.com",
    "SMTP_USERNAME": "mailer",
    "SMTP_PASSWORD": "mail-secret",
}


def test_email_is_off_without_a_host(unit_env: dict[str, str]) -> None:
    settings = load_settings(unit_env)

    assert settings.mail is None
    assert settings.to_flask_config()["MAIL_ENABLED"] is False


def test_other_smtp_values_are_ignored_while_the_host_is_empty(unit_env: dict[str, str]) -> None:
    assert load_settings({**unit_env, "SMTP_PORT": "not a number", "SMTP_FROM": ""}).mail is None


def test_defaults_apply_once_the_host_is_set(unit_env: dict[str, str]) -> None:
    settings = load_settings({**unit_env, **SMTP})

    assert settings.mail == MailSettings(
        host="smtp.example.com",
        port=587,
        username="mailer",
        password="mail-secret",
        sender="noreply@example.com",
        security="starttls",
        timeout_s=10,
    )
    assert settings.to_flask_config()["MAIL_ENABLED"] is True


def test_the_password_is_not_in_the_repr_or_in_to_flask_config(unit_env: dict[str, str]) -> None:
    settings = load_settings({**unit_env, **SMTP})

    assert "mail-secret" not in repr(settings)
    assert "mail-secret" not in str(settings.to_flask_config())


def test_the_password_is_used_as_given_not_trimmed(unit_env: dict[str, str]) -> None:
    mail = load_settings({**unit_env, **SMTP, "SMTP_PASSWORD": " pass word "}).mail

    assert mail is not None
    assert mail.password == " pass word "


def test_a_server_without_login_is_allowed(unit_env: dict[str, str]) -> None:
    env = {**unit_env, **SMTP, "SMTP_USERNAME": "", "SMTP_PASSWORD": "", "SMTP_SECURITY": "none"}

    mail = load_settings(env).mail

    assert mail is not None
    assert (mail.username, mail.security) == ("", "none")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"SMTP_FROM": ""}, "SMTP_FROM is required"),
        ({"SMTP_FROM": "not-an-address"}, "SMTP_FROM must be an email address"),
        ({"SMTP_FROM": "Platform <noreply@example.com>"}, "SMTP_FROM must be an email address"),
        ({"SMTP_FROM": "a@example.com\nBcc: b@example.com"}, "SMTP_FROM must be an email address"),
        ({"SMTP_PASSWORD": ""}, "SMTP_USERNAME and SMTP_PASSWORD must be set together"),
        ({"SMTP_USERNAME": ""}, "SMTP_USERNAME and SMTP_PASSWORD must be set together"),
        ({"SMTP_USERNAME": "mailer\u0107"}, "SMTP_USERNAME and SMTP_PASSWORD must contain only ASCII"),
        ({"SMTP_PASSWORD": "lozinka\u0161"}, "SMTP_USERNAME and SMTP_PASSWORD must contain only ASCII"),
        ({"SMTP_SECURITY": "none"}, "SMTP_SECURITY=none would send the SMTP login unencrypted"),
        ({"SMTP_PORT": "0"}, "SMTP_PORT must be at least 1"),
        ({"SMTP_PORT": "70000"}, "SMTP_PORT must be at most 65535"),
        ({"SMTP_PORT": "smtp"}, "SMTP_PORT must be a whole number"),
        ({"SMTP_SECURITY": "tls13"}, "SMTP_SECURITY must be one of none, ssl, starttls"),
        ({"SMTP_TIMEOUT_S": str(MAX_SMTP_TIMEOUT_S + 1)}, f"SMTP_TIMEOUT_S must be at most {MAX_SMTP_TIMEOUT_S}"),
    ],
)
def test_invalid_smtp_settings_are_rejected(unit_env: dict[str, str], change: dict[str, str], message: str) -> None:
    with pytest.raises(ConfigError, match=message) as error:
        load_settings({**unit_env, **SMTP, **change})

    assert "mail-secret" not in str(error.value)
