"""Notification model against docs/contracts/db-schema.md (C3)."""

from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any

import pytest
from flask import Flask

from app.extensions import db
from app.notifications import services
from app.notifications.types import NotificationType
from tests.activity import c3_model_contract as contract
from tests.activity.c3_model_schema import C3Database, c3_database, violates

TIMESTAMP = "TIMESTAMP WITH TIME ZONE"
AUTHOR_ID, FOLLOWER_ID = 1, 2
TRAIL_ID = 1


def test_notifications_matches_the_contract() -> None:
    table = db.metadata.tables["notifications"]

    assert contract.columns(table) == {
        "id": "INTEGER GENERATED ALWAYS AS IDENTITY",
        "user_id": "INTEGER NOT NULL",
        "type": "VARCHAR(32) NOT NULL",
        "trail_id": "INTEGER",
        "log_id": "INTEGER",
        "message": "VARCHAR(500) NOT NULL",
        "payload": "JSONB DEFAULT '{}'::jsonb NOT NULL",
        "event_key": "VARCHAR(200) NOT NULL",
        "is_read": "BOOLEAN DEFAULT false NOT NULL",
        "read_at": TIMESTAMP,
        "created_at": f"{TIMESTAMP} DEFAULT now() NOT NULL",
    }
    assert contract.primary_key(table) == ("pk_notifications", ["id"])
    assert not table.c.id.nullable  # the DDL of an identity column leaves NOT NULL implicit
    assert contract.foreign_keys(table) == {
        "user_id": ("users.id", "CASCADE"),
        "trail_id": ("trails.id", "CASCADE"),
        "log_id": ("trail_logs.id", "SET NULL"),
    }
    assert contract.checks(table) == {
        "ck_notifications_type": "type IN ('trail_log', 'storm_alert')",
        "ck_notifications_read_state": "(is_read AND read_at IS NOT NULL) OR (NOT is_read AND read_at IS NULL)",
    }
    assert contract.uniques(table) == {"uq_notifications_user_event_key": ["user_id", "event_key"]}
    assert contract.indexes(table) == {"ix_notifications_user_unread": "(user_id, is_read, created_at DESC)"}


def test_column_lengths_match_the_service_limits() -> None:
    table = db.metadata.tables["notifications"]

    assert getattr(table.c.message.type, "length", None) == services.MAX_MESSAGE_LENGTH
    assert getattr(table.c.event_key.type, "length", None) == services.MAX_EVENT_KEY_LENGTH


@pytest.fixture
def database(integration_app: Flask) -> Iterator[C3Database]:
    with c3_database(db.engine) as c3:
        c3.insert("users", id=AUTHOR_ID)
        c3.insert("users", id=FOLLOWER_ID)
        c3.insert("trails", id=TRAIL_ID)
        yield c3


def notification_values(**overrides: Any) -> dict[str, Any]:
    return {
        "user_id": FOLLOWER_ID,
        "type": NotificationType.TRAIL_LOG,
        "trail_id": TRAIL_ID,
        "message": "New traversal",
        "event_key": "trail_log:1",
        **overrides,
    }


def insert_author_log(database: C3Database) -> int:
    log = database.insert(
        "trail_logs",
        user_id=AUTHOR_ID,
        trail_id=TRAIL_ID,
        traversed_on=date(2026, 6, 1),
        duration_min=90,
        distance_km=5,
        weather_condition="sunny",
    )
    return int(log["id"])


@pytest.mark.integration
def test_notification_defaults(database: C3Database) -> None:
    row = database.insert("notifications", **notification_values())

    assert row["payload"] == {}
    assert row["is_read"] is False
    assert row["read_at"] is None
    assert row["log_id"] is None
    assert row["created_at"].tzinfo is not None


@pytest.mark.integration
@pytest.mark.parametrize("kind", list(NotificationType))
def test_notification_accepts_every_type_without_a_trail(database: C3Database, kind: NotificationType) -> None:
    row = database.insert("notifications", **notification_values(type=kind, trail_id=None))

    assert row["type"] == kind.value


@pytest.mark.integration
def test_notification_rejects_an_unknown_type(database: C3Database) -> None:
    with violates("ck_notifications_type"):
        database.insert("notifications", **notification_values(type="comment"))


@pytest.mark.integration
def test_read_state_is_consistent(database: C3Database) -> None:
    read_at = datetime(2026, 6, 1, 12, tzinfo=UTC)
    row = database.insert("notifications", **notification_values(is_read=True, read_at=read_at))

    assert row["read_at"] == read_at
    with violates("ck_notifications_read_state"):
        database.insert("notifications", **notification_values(event_key="a", is_read=True))
    with violates("ck_notifications_read_state"):
        database.insert("notifications", **notification_values(event_key="b", read_at=read_at))


@pytest.mark.integration
def test_event_key_is_unique_per_user(database: C3Database) -> None:
    database.insert("notifications", **notification_values())
    database.insert("notifications", **notification_values(user_id=AUTHOR_ID))

    with violates("uq_notifications_user_event_key"):
        database.insert("notifications", **notification_values())


@pytest.mark.integration
def test_deleting_the_log_keeps_the_notification(database: C3Database) -> None:
    log_id = insert_author_log(database)
    database.insert("notifications", **notification_values(log_id=log_id))

    database.delete("trail_logs", log_id)

    [row] = database.rows("notifications")
    assert row["log_id"] is None
    assert row["trail_id"] == TRAIL_ID


@pytest.mark.integration
def test_deleting_a_user_deletes_their_notifications_and_unlinks_their_logs(database: C3Database) -> None:
    log_id = insert_author_log(database)
    database.insert("notifications", **notification_values(log_id=log_id))
    database.insert("notifications", **notification_values(user_id=AUTHOR_ID))

    database.delete("users", AUTHOR_ID)

    [row] = database.rows("notifications")
    assert (row["user_id"], row["log_id"]) == (FOLLOWER_ID, None)


@pytest.mark.integration
def test_deleting_the_trail_deletes_its_notifications(database: C3Database) -> None:
    log_id = insert_author_log(database)
    database.insert("notifications", **notification_values(log_id=log_id))
    database.insert("notifications", **notification_values(trail_id=None, event_key="general"))

    database.delete("trails", TRAIL_ID)

    assert [row["event_key"] for row in database.rows("notifications")] == ["general"]
