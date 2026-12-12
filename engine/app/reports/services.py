"""Report services used by other modules (docs/contracts/module-interfaces.md, C3 and C4 "Storm worker").

STUB (T-1.1): ``purge_expired_reports`` deletes nothing until the reports model exists.
"""

import logging

logger = logging.getLogger(__name__)


def purge_expired_reports() -> int:
    """Delete every report whose ``expires_at`` is in the past, including its stored PDF (REQ-56, REQ-63).

    Called by C4's storm worker once per cycle, independent of the weather API. Expired reports are already treated as
    missing by the report endpoints (``api/reports.md``), so the purge only frees space.

    Returns:
        Number of deleted reports (0 when nothing has expired).

    Raises:
        sqlalchemy.exc.OperationalError: database unavailable (the storm worker logs it and continues the cycle).

    Idempotency: yes. A second call deletes nothing new. Commits its own transaction.
    """
    # STUB (T-1.1): replaced in T-1.2 when the reports model and migration exist.
    logger.debug("reports stub: purge_expired_reports deleted 0 reports")
    return 0
