"""Stub behaviour of enqueue_comment_email (module-interfaces.md, C1)."""

import logging

import pytest

from app.email.services import enqueue_comment_email


def test_logs_and_returns(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO):
        enqueue_comment_email(12)
    assert "comment=12" in caplog.text


@pytest.mark.parametrize("bad", [0, -1, True, "5"])
def test_rejects_invalid_ids(bad: object) -> None:
    with pytest.raises(ValueError, match="positive integer"):
        enqueue_comment_email(bad)  # type: ignore[arg-type]
