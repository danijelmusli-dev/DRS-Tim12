"""Registration rules of api/auth.md (REQ-12, REQ-69)."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from marshmallow import ValidationError

from app.users.schemas import NewUser, RegistrationSchema

VALID: dict[str, Any] = {
    "first_name": "Marko",
    "last_name": "Marković",
    "email": "marko@example.com",
    "password": "Secret123",
    "birth_date": "1994-05-17",
    "gender": "male",
    "country": "Srbija",
    "street": "Knez Mihailova",
    "street_number": "12a",
}


def load(**changes: Any) -> NewUser:
    data = {**VALID, **changes}
    new_user: NewUser = RegistrationSchema().load({key: value for key, value in data.items() if value is not ...})
    return new_user


def failed_fields(**changes: Any) -> set[str]:
    with pytest.raises(ValidationError) as caught:
        load(**changes)
    return set(caught.value.messages_dict)


def test_valid_data_gives_a_new_user() -> None:
    assert load() == NewUser(**{**VALID, "birth_date": date(1994, 5, 17)})


def test_text_fields_are_trimmed() -> None:
    new_user = load(first_name="  Marko ", street="\tKnez Mihailova  ")
    assert (new_user.first_name, new_user.street) == ("Marko", "Knez Mihailova")


def test_email_is_trimmed_and_lower_cased() -> None:
    assert load(email="  Marko.M@Example.COM ").email == "marko.m@example.com"


def test_password_is_kept_as_typed() -> None:
    assert load(password=" Secret 123 ").password == " Secret 123 "


@pytest.mark.parametrize("field", list(VALID))
def test_every_field_is_required(field: str) -> None:
    assert failed_fields(**{field: ...}) == {field}


@pytest.mark.parametrize("field", ["first_name", "last_name", "country", "street", "street_number"])
def test_blank_text_is_rejected(field: str) -> None:
    assert failed_fields(**{field: "   "}) == {field}


@pytest.mark.parametrize(
    ("field", "limit"),
    [("first_name", 50), ("last_name", 50), ("country", 100), ("street", 150), ("street_number", 20)],
)
def test_text_length_limit(field: str, limit: int) -> None:
    assert load(**{field: "a" * limit})
    assert failed_fields(**{field: "a" * (limit + 1)}) == {field}


@pytest.mark.parametrize("field", ["first_name", "last_name", "country", "street", "street_number"])
@pytest.mark.parametrize(
    "bad",
    [
        "Mar\nko",
        "Mar\x00ko",
        "Mar\tko",
        "Mar\x7fko",
        "Mar\ud800ko",  # lone surrogate: cannot be encoded as UTF-8
        "\u200b",  # zero-width space only: looks empty
        "Mar\u202eko",  # right-to-left override
        "Mar\u2028ko",  # line separator
    ],
)
def test_control_characters_are_rejected(field: str, bad: str) -> None:
    assert failed_fields(**{field: bad}) == {field}


@pytest.mark.parametrize(
    "email",
    [
        "marko",
        "marko@",
        "@example.com",
        "marko@example",
        "marko@@example.com",
        "marko @example.com",
        "marko@exa mple.com",
        "marko@-example.com",
        "marko@example..com",
        "mařko@example.com",
        "\u212a@example.com",  # Kelvin sign: lower() would turn it into the ASCII "k"
        "marko@exampl\u212a.com",
        "a..b@example.com",
        ".a@example.com",
        "a.@example.com",
        "a@b.1",
        "a@example.c",
        "a@example.c0m",
        "marko@exämple.com",
        "a" * 65 + "@example.com",
        "a@" + "b" * 250 + ".com",
        "",
    ],
)
def test_bad_emails_are_rejected(email: str) -> None:
    assert failed_fields(email=email) == {"email"}


def test_email_limit_is_254_characters() -> None:
    def email_of(last_label_length: int) -> str:
        return f"a@{'b' * 61}.{'b' * 61}.{'b' * 61}.{'b' * last_label_length}.com"

    assert len(email_of(62)) == 254
    assert load(email=email_of(62))
    assert len(email_of(63)) == 255
    assert failed_fields(email=email_of(63)) == {"email"}


def test_email_surrounding_whitespace_is_trimmed() -> None:
    assert load(email="marko@example.com\n").email == "marko@example.com"


@pytest.mark.parametrize(
    "password",
    ["Short1a", "onlyletters", "12345678", "a" * 129 + "1", "Secret\n123", "Secret\ud800123", "Secret\u200b123"],
)
def test_bad_passwords_are_rejected(password: str) -> None:
    assert failed_fields(password=password) == {"password"}


def test_password_length_limits() -> None:
    assert load(password="a1" + "x" * 6)
    assert load(password="a1" + "x" * 126)


@pytest.mark.parametrize(
    "value",
    ["1994-5-17", "17.05.1994", "not a date", "", "1899-12-31", "0001-01-01", "19940517", "1994-W20-2", "1994-02-30"],
)
def test_bad_birth_dates_are_rejected(value: str) -> None:
    assert failed_fields(birth_date=value) == {"birth_date"}


def test_birth_date_must_not_be_in_the_future() -> None:
    tomorrow = (datetime.now(UTC) + timedelta(days=2)).date().isoformat()
    assert failed_fields(birth_date=tomorrow) == {"birth_date"}
    assert load(birth_date=datetime.now(UTC).date().isoformat())
    assert load(birth_date="1900-01-01")


@pytest.mark.parametrize("gender", ["Male", "m", "", "unknown"])
def test_bad_gender_is_rejected(gender: str) -> None:
    assert failed_fields(gender=gender) == {"gender"}


@pytest.mark.parametrize("gender", ["male", "female", "other"])
def test_valid_genders(gender: str) -> None:
    assert load(gender=gender).gender == gender


@pytest.mark.parametrize("field", ["role", "id", "avatar_url", "password_hash", "created_at", "unexpected"])
def test_unknown_fields_are_rejected(field: str) -> None:
    assert failed_fields(**{field: "admin"}) == {field}


@pytest.mark.parametrize("field", [name for name in VALID if name != "birth_date"])
@pytest.mark.parametrize("value", [123, None, ["a"], {"a": 1}, True])
def test_non_string_values_are_rejected(field: str, value: Any) -> None:
    assert failed_fields(**{field: value}) == {field}


def test_new_user_repr_hides_the_password() -> None:
    assert "Secret123" not in repr(load())
