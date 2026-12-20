"""Report model against docs/contracts/db-schema.md (C3)."""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from flask import Flask

from app.extensions import db
from app.reports.models import ReportStatus
from tests.activity import c3_model_contract as contract
from tests.activity.c3_model_schema import C3Database, c3_database, violates

TIMESTAMP = "TIMESTAMP WITH TIME ZONE"
EXPIRES_AT = datetime(2026, 6, 2, 12, tzinfo=UTC)


def test_reports_matches_the_contract() -> None:
    table = db.metadata.tables["reports"]

    assert contract.columns(table) == {
        "id": "INTEGER GENERATED ALWAYS AS IDENTITY",
        "job_id": "VARCHAR(64) NOT NULL",
        "created_by": "INTEGER",
        "status": "VARCHAR(16) DEFAULT 'queued' NOT NULL",
        "content": "BYTEA",
        "error": "VARCHAR(500)",
        "created_at": f"{TIMESTAMP} DEFAULT now() NOT NULL",
        "started_at": TIMESTAMP,
        "finished_at": TIMESTAMP,
        "expires_at": f"{TIMESTAMP} NOT NULL",
    }
    assert contract.primary_key(table) == ("pk_reports", ["id"])
    assert not table.c.id.nullable  # the DDL of an identity column leaves NOT NULL implicit
    assert contract.foreign_keys(table) == {"created_by": ("users.id", "SET NULL")}
    assert contract.checks(table) == {
        "ck_reports_status": "status IN ('queued', 'running', 'done', 'failed')",
        "ck_reports_content_when_done": "status <> 'done' OR content IS NOT NULL",
    }
    assert contract.uniques(table) == {"uq_reports_job_id": ["job_id"]}
    assert contract.indexes(table) == {
        "ix_reports_created_by_created_at": "(created_by, created_at DESC)",
        "ix_reports_expires_at": "(expires_at)",
    }


@pytest.fixture
def database(integration_app: Flask) -> Iterator[C3Database]:
    with c3_database(db.engine) as c3:
        c3.insert("users", id=1)
        yield c3


def report_values(**overrides: Any) -> dict[str, Any]:
    return {"job_id": "job-1", "created_by": 1, "expires_at": EXPIRES_AT, **overrides}


@pytest.mark.integration
def test_report_defaults(database: C3Database) -> None:
    row = database.insert("reports", **report_values())

    assert row["status"] == ReportStatus.QUEUED
    assert row["created_at"].tzinfo is not None
    assert [row[name] for name in ("content", "error", "started_at", "finished_at")] == [None] * 4


@pytest.mark.integration
@pytest.mark.parametrize("status", list(ReportStatus))
def test_report_accepts_every_status(database: C3Database, status: ReportStatus) -> None:
    content = b"%PDF" if status is ReportStatus.DONE else None

    assert database.insert("reports", **report_values(status=status, content=content))["status"] == status.value


@pytest.mark.integration
def test_report_rejects_an_unknown_status(database: C3Database) -> None:
    with violates("ck_reports_status"):
        database.insert("reports", **report_values(status="cancelled"))


@pytest.mark.integration
def test_done_report_needs_content(database: C3Database) -> None:
    with violates("ck_reports_content_when_done"):
        database.insert("reports", **report_values(status=ReportStatus.DONE))

    row = database.insert("reports", **report_values())
    with violates("ck_reports_content_when_done"):
        database.update("reports", row["id"], status=ReportStatus.DONE)


@pytest.mark.integration
def test_job_id_is_unique(database: C3Database) -> None:
    database.insert("reports", **report_values())

    with violates("uq_reports_job_id"):
        database.insert("reports", **report_values())


@pytest.mark.integration
def test_deleting_the_admin_keeps_the_report(database: C3Database) -> None:
    database.insert("reports", **report_values())

    database.delete("users", 1)

    [row] = database.rows("reports")
    assert row["created_by"] is None
