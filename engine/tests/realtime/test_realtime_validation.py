"""Shared argument checks."""

from typing import Any

import pytest

from app.realtime.validation import (
    ensure_json_object,
    ensure_optional_positive_id,
    ensure_positive_id,
    ensure_text,
)


@pytest.mark.parametrize("payload", [{}, {"a": [1, 2.5, None, True, "č"]}, {"nested": {"x": {"y": []}}}])
def test_json_object_accepts_plain_json(payload: dict[str, Any]) -> None:
    ensure_json_object(payload)


def test_json_object_rejects_circular_reference() -> None:
    payload: dict[str, Any] = {}
    payload["self"] = payload
    with pytest.raises(ValueError, match="not JSON-serialisable"):
        ensure_json_object(payload)


@pytest.mark.parametrize("payload", [{1: "a"}, {"a": {None: 1}}, {"t": (1, 2)}], ids=["int-key", "none-key", "tuple"])
def test_json_object_rejects_values_that_change_in_json(payload: dict[Any, Any]) -> None:
    with pytest.raises(ValueError, match="changes when encoded"):
        ensure_json_object(payload)


def test_json_object_error_uses_given_name() -> None:
    with pytest.raises(ValueError, match=r"^extra must be a dict"):
        ensure_json_object([], name="extra")


@pytest.mark.parametrize("value", [1, 42, 2**40])
def test_positive_id_accepts(value: int) -> None:
    ensure_positive_id(value, name="id")


@pytest.mark.parametrize("value", [0, -1, True, False, 1.0, "1", None])
def test_positive_id_rejects(value: Any) -> None:
    with pytest.raises(ValueError, match=r"^log_id must be a positive integer"):
        ensure_positive_id(value, name="log_id")


def test_optional_positive_id() -> None:
    ensure_optional_positive_id(None, name="log_id")
    ensure_optional_positive_id(3, name="log_id")
    with pytest.raises(ValueError, match="log_id"):
        ensure_optional_positive_id(0, name="log_id")


@pytest.mark.parametrize("value", ["a", "x" * 10, "Šar"])
def test_text_accepted(value: str) -> None:
    ensure_text(value, name="t", max_length=10)


def test_text_newlines_only_when_allowed() -> None:
    ensure_text("line one\nline two\ttab", name="t", max_length=50, allow_newlines=True)
    with pytest.raises(ValueError, match="control characters"):
        ensure_text("a\nb", name="t", max_length=50)


@pytest.mark.parametrize("value", ["a\x00b", "a\rb", "a\x1bb", "a\x7fb"])
def test_text_rejects_control_characters_even_with_newlines(value: str) -> None:
    with pytest.raises(ValueError, match="control characters"):
        ensure_text(value, name="t", max_length=50, allow_newlines=True)


@pytest.mark.parametrize("value", ["", "   ", None, 1, "x" * 11])
def test_text_rejects_blank_wrong_type_or_too_long(value: Any) -> None:
    with pytest.raises(ValueError, match="^t must"):
        ensure_text(value, name="t", max_length=10)
