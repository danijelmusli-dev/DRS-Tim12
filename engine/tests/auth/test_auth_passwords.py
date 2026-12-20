"""argon2id password hashing (REQ-70)."""

from argon2 import Type, extract_parameters

from app.auth.passwords import hash_password, verify_password

MIN_MEMORY_KIB = 19 * 1024  # OWASP minimum for argon2id with t=2
MIN_TIME_COST = 2


def test_hash_is_argon2id_and_not_the_password() -> None:
    password_hash = hash_password("Secret123")
    assert password_hash.startswith("$argon2id$")
    assert "Secret123" not in password_hash


def test_same_password_gets_different_hashes() -> None:
    assert hash_password("Secret123") != hash_password("Secret123")


def test_verify_accepts_the_right_password() -> None:
    assert verify_password(hash_password("Secret123"), "Secret123") is True


def test_verify_rejects_a_wrong_password() -> None:
    assert verify_password(hash_password("Secret123"), "secret123") is False


def test_verify_rejects_an_unreadable_hash() -> None:
    assert verify_password("not-a-hash", "Secret123") is False


def test_hash_parameters_are_not_weaker_than_the_documented_minimum() -> None:
    parameters = extract_parameters(hash_password("Secret123"))
    assert parameters.type is Type.ID
    assert parameters.memory_cost >= MIN_MEMORY_KIB
    assert parameters.time_cost >= MIN_TIME_COST
