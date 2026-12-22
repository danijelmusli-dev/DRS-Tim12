"""How the users module writes database timestamps in the API and in events: ISO 8601 UTC, whole seconds, ``Z``."""

from datetime import UTC, datetime
from typing import Final

TIMESTAMP_FORMAT: Final = "%Y-%m-%dT%H:%M:%SZ"


def format_timestamp(moment: datetime) -> str:
    """``2026-12-10T09:15:00Z`` for a timezone-aware ``moment``."""
    return moment.astimezone(UTC).strftime(TIMESTAMP_FORMAT)
