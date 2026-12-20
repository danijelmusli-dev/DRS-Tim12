"""argon2id password hashing (REQ-70)."""

from app.auth.passwords import hash_password, verify_password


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
