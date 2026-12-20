"""Model of the reports module: PDF report jobs (docs/contracts/db-schema.md, C3). Owner: C3 Nikola.

``users`` (C1) is referenced by name only, so this module imports nothing from it.
"""

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Final

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db

if TYPE_CHECKING:
    # mypy cannot follow the generated ``db.Model``; for type checking it is the declarative base behind it.
    from app.extensions import Base as Model
else:
    Model = db.Model


class ReportStatus(StrEnum):
    """Life cycle of a PDF report job (REQ-56, REQ-63)."""

    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


_STATUS_VALUES: Final = ", ".join(f"'{status.value}'" for status in ReportStatus)


class Report(Model):
    """A requested PDF report; the finished file is kept in the database until it expires (REQ-56, REQ-63, REQ-79)."""

    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(Integer, Identity(always=True), primary_key=True)
    job_id: Mapped[str] = mapped_column(String(64))  # RQ job id, the public identifier in the API
    created_by: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(16), server_default=ReportStatus.QUEUED.value)  # a ReportStatus value
    content: Mapped[bytes | None] = mapped_column(LargeBinary)
    error: Mapped[str | None] = mapped_column(String(500))  # short, non-sensitive reason
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("job_id", name="uq_reports_job_id"),
        CheckConstraint(f"status IN ({_STATUS_VALUES})", name="status"),
        CheckConstraint(f"status <> '{ReportStatus.DONE.value}' OR content IS NOT NULL", name="content_when_done"),
        Index("ix_reports_expires_at", "expires_at"),
    )


Index("ix_reports_created_by_created_at", Report.created_by, Report.created_at.desc())
