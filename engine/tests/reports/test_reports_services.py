"""purge_expired_reports stub (module-interfaces.md, C4 "Storm worker" step 1)."""

import inspect
import logging

import pytest

from app.reports import services
from app.reports.services import purge_expired_reports


def test_signature() -> None:
    signature = inspect.signature(purge_expired_reports)
    assert not signature.parameters
    assert signature.return_annotation is int


def test_stub_returns_zero_and_logs(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG, logger=services.__name__):
        assert purge_expired_reports() == 0
    assert "reports stub" in caplog.text


def test_stub_is_idempotent() -> None:
    assert purge_expired_reports() == purge_expired_reports() == 0
