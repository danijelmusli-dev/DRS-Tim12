"""Argument checks shared by the emit helpers and the notification services."""

import json
import re
from typing import Any

# C0 control characters and DEL. They break log lines (forged entries) and PostgreSQL rejects NUL in text columns.
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
# Same, but newlines and tabs are allowed (multi-line human-readable text).
_CONTROL_CHARS_EXCEPT_WHITESPACE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def ensure_json_object(payload: Any, *, name: str = "payload") -> None:
    """Raise ``ValueError`` unless ``payload`` is a dict that survives a strict JSON round trip unchanged.

    Strict means no NaN / Infinity (not valid JSON), only JSON types (no datetime, set, bytes, tuple, ...) and only
    string keys (``json.dumps`` would silently turn ``{1: "a"}`` into ``{"1": "a"}``).
    """
    if not isinstance(payload, dict):
        # ValueError, not TypeError: the emit/notification contracts promise ValueError for a bad payload.
        raise ValueError(f"{name} must be a dict, got {type(payload).__name__}")  # noqa: TRY004
    try:
        round_trip = json.loads(json.dumps(payload, allow_nan=False))
    except (TypeError, ValueError) as error:
        raise ValueError(f"{name} is not JSON-serialisable: {error}") from error
    if round_trip != payload:
        raise ValueError(f"{name} changes when encoded as JSON (non-string keys or tuples)")


def ensure_positive_id(value: Any, *, name: str) -> None:
    """Raise ``ValueError`` unless ``value`` is a positive ``int`` (``bool`` is rejected)."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer, got {value!r}")


def ensure_optional_positive_id(value: Any, *, name: str) -> None:
    """Like ``ensure_positive_id``, but ``None`` is allowed."""
    if value is not None:
        ensure_positive_id(value, name=name)


def ensure_text(value: Any, *, name: str, max_length: int, allow_newlines: bool = False) -> None:
    """Raise ``ValueError`` unless ``value`` is a non-blank string of at most ``max_length`` characters.

    Control characters are rejected (newlines and tabs only when ``allow_newlines``).
    """
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    if len(value) > max_length:
        raise ValueError(f"{name} must be at most {max_length} characters, got {len(value)}")
    forbidden = _CONTROL_CHARS_EXCEPT_WHITESPACE if allow_newlines else _CONTROL_CHARS
    if forbidden.search(value):
        raise ValueError(f"{name} must not contain control characters")
