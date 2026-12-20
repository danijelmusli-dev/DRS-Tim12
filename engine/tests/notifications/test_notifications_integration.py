"""Notifications against a real PostgreSQL: services, routes and the T-1.9 acceptance criteria."""

import logging
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any, Final

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import Table, delete, inspect, select, text, update
from sqlalchemy.dialects.postgresql import insert

from app.activity.models import Follow, TrailLog
from app.auth.types import Role
from app.extensions import db
from app.notifications import services
from app.notifications.models import Notification
from app.notifications.services import create_notification, notify_followers
from app.notifications.types import NotificationType
from app.trails.models import Massif, Trail
from app.trails.types import Difficulty, Season, StartTimeOfDay, TrailType
from app.users.models import User
from app.users.schemas import NewUser
from app.users.services import create_user

pytestmark = pytest.mark.integration

PASSWORD: Final = "Secret123"
NEEDED_TABLES: Final = ("users", "massifs", "trails", "trail_logs", "follows", "notifications")
WAIT_S: Final = 10


@dataclass
class World:
    """One trail with an author, two followers and a bystander; only these rows are removed afterwards."""

    app: Flask
    massif_id: int = 0
    trail_id: int = 0
    user_ids: list[int] = field(default_factory=list)
    emails: dict[int, str] = field(default_factory=dict)

    @property
    def author(self) -> int:
        return self.user_ids[0]

    @property
    def first(self) -> int:
        return self.user_ids[1]

    @property
    def second(self) -> int:
        return self.user_ids[2]

    @property
    def bystander(self) -> int:
        return self.user_ids[3]

    def add_user(self, role: Role = "hiker") -> int:
        email = f"t19-{uuid.uuid4().hex}@example.com"
        user = create_user(
            NewUser(
                first_name="Ana",
                last_name="Jović",
                email=email,
                password=PASSWORD,
                birth_date=date(1994, 5, 17),
                gender="female",
                country="Srbija",
                street="Knez Mihailova",
                street_number="12a",
            ),
            role,
        )
        self.user_ids.append(user.id)
        self.emails[user.id] = email
        return user.id

    def follow(self, user_id: int) -> None:
        db.session.add(Follow(user_id=user_id, trail_id=self.trail_id))
        db.session.commit()

    def rows(self) -> list[Notification]:
        db.session.rollback()  # a fresh snapshot, without cached objects
        statement = select(Notification).where(Notification.user_id.in_(self.user_ids)).order_by(Notification.id)
        return list(db.session.scalars(statement))

    def recipients(self) -> list[int]:
        return sorted(row.user_id for row in self.rows())


def _missing_tables() -> list[Table]:
    existing = set(inspect(db.engine).get_table_names())
    return [db.metadata.tables[name] for name in NEEDED_TABLES if name not in existing]


@pytest.fixture
def world(integration_app: Flask) -> Iterator[World]:
    """Works on an empty database and on one that already has the schema; drops only the tables it created."""
    created = _missing_tables()
    db.metadata.create_all(db.engine, tables=created)
    world = World(integration_app)
    try:
        author = world.add_user("author")
        massif = Massif(name=f"t19-{uuid.uuid4().hex}")
        db.session.add(massif)
        db.session.flush()
        trail = Trail(
            author_id=author,
            massif_id=massif.id,
            name="Midžor",
            trail_type=next(iter(TrailType)),
            length_km=12,
            ascent_m=900,
            peak_elevation_m=2169,
            peak_lat=43.39,
            peak_lon=22.68,
            season=next(iter(Season)),
            start_time_of_day=next(iter(StartTimeOfDay)),
            duration_min=300,
            difficulty=next(iter(Difficulty)),
            group_size=4,
            equipment="Čizme",
        )
        db.session.add(trail)
        db.session.commit()
        world.massif_id, world.trail_id = massif.id, trail.id
        for _ in range(3):
            world.add_user()
        world.follow(world.first)
        world.follow(world.second)
        yield world
    finally:
        db.session.rollback()
        # Trails, follows, logs and notifications go with their users (ON DELETE CASCADE).
        db.session.execute(delete(User).where(User.id.in_(world.user_ids)))
        db.session.execute(delete(Massif).where(Massif.id == world.massif_id))
        db.session.commit()
        db.session.remove()
        db.metadata.drop_all(db.engine, tables=created)


@pytest.fixture
def emitted(monkeypatch: pytest.MonkeyPatch) -> list[tuple[int, str, dict[str, Any]]]:
    sent: list[tuple[int, str, dict[str, Any]]] = []
    monkeypatch.setattr(
        services, "emit_to_user", lambda user_id, event, payload: sent.append((user_id, event, payload))
    )
    return sent


Emitted = list[tuple[int, str, dict[str, Any]]]


def notify(world: World, key: str = "storm:1", **arguments: Any) -> int:
    return notify_followers(world.trail_id, NotificationType.STORM_ALERT, "Upozorenje", key, **arguments)


def create(world: World, user_id: int, key: str = "one", **arguments: Any) -> int | None:
    return create_notification(user_id, NotificationType.TRAIL_LOG, "Nova tura", key, **arguments)


def auth(client: FlaskClient, world: World, user_id: int) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"email": world.emails[user_id], "password": PASSWORD})
    assert response.status_code == 200, response.get_json()
    return {"Authorization": f"Bearer {response.get_json()['data']['access_token']}"}


def test_repeated_notify_stores_one_row_each_and_emits_once(world: World, emitted: Emitted) -> None:
    assert notify(world, payload={"trail_name": "Midžor"}) == 2
    assert len(emitted) == 2

    assert notify(world, payload={"trail_name": "Midžor"}) == 0

    assert world.recipients() == sorted([world.first, world.second])
    assert len(emitted) == 2


def test_stored_row_and_event_match_the_contract(world: World, emitted: Emitted) -> None:
    create(world, world.first, "older")
    new_id = create(world, world.first, "newer", trail_id=world.trail_id, payload={"trail_name": "Midžor"})

    user_id, event, payload = emitted[-1]
    assert (user_id, event) == (world.first, "notification.created")
    assert payload["unread_count"] == 2
    notification = payload["notification"]
    assert payload["occurred_at"] == notification["created_at"]
    assert notification["created_at"].endswith("Z")
    assert {
        key: notification[key] for key in ("id", "type", "trail_id", "log_id", "message", "payload", "is_read")
    } == {
        "id": new_id,
        "type": "trail_log",
        "trail_id": world.trail_id,
        "log_id": None,
        "message": "Nova tura",
        "payload": {"trail_name": "Midžor"},
        "is_read": False,
    }
    assert "event_key" not in notification
    assert world.rows()[0].payload == {}


def test_create_returns_none_for_a_duplicate(world: World, emitted: Emitted) -> None:
    assert create(world, world.first) is not None
    assert create(world, world.first) is None
    assert create(world, world.second) is not None
    assert len(emitted) == 2


def test_every_recipient_gets_their_own_unread_count(world: World, emitted: Emitted) -> None:
    create(world, world.first, "earlier")
    emitted.clear()

    notify(world)

    assert {user_id: payload["unread_count"] for user_id, _, payload in emitted} == {world.first: 2, world.second: 1}


def test_bystander_and_excluded_user_get_nothing(world: World, emitted: Emitted) -> None:
    log = TrailLog(
        user_id=world.first,
        trail_id=world.trail_id,
        traversed_on=date(2026, 6, 1),
        duration_min=90,
        distance_km=5,
        weather_condition="sunny",
    )
    db.session.add(log)
    db.session.commit()
    log_id = log.id

    assert notify(world, exclude_user_id=world.first, log_id=log_id) == 1

    assert world.recipients() == [world.second]
    assert [user_id for user_id, _, _ in emitted] == [world.second]
    assert world.rows()[0].log_id == log_id


def test_huge_excluded_id_excludes_nobody(world: World, emitted: Emitted) -> None:
    assert notify(world, exclude_user_id=10**12) == 2


@pytest.mark.parametrize(
    "call",
    [
        lambda world: create(world, 2**31 - 1),
        lambda world: create(world, world.first, trail_id=2**31 - 1),
        lambda world: create(world, world.first, log_id=2**31 - 1),
        lambda world: notify_followers(2**31 - 1, NotificationType.STORM_ALERT, "x", "k"),
        lambda world: notify(world, log_id=2**31 - 1),
        lambda world: notify(world, exclude_user_id=world.first, log_id=2**31 - 1),
    ],
    ids=["user", "trail", "log", "followers-trail", "followers-log", "followers-log-one"],
)
def test_missing_reference_is_a_lookup_error_and_the_session_stays_usable(
    world: World, emitted: Emitted, call: Callable[[World], Any]
) -> None:
    with pytest.raises(LookupError) as raised:
        call(world)

    assert raised.value.__cause__ is None
    assert emitted == []
    assert create(world, world.first, "after") is not None
    assert world.recipients() == [world.first]


def test_missing_log_without_followers_is_still_a_lookup_error(world: World, emitted: Emitted) -> None:
    db.session.execute(delete(Follow).where(Follow.trail_id == world.trail_id))
    db.session.commit()

    assert notify(world) == 0
    with pytest.raises(LookupError):
        notify(world, "other", log_id=2**31 - 1)


def _in_new_context(app: Flask, work: Callable[[], Any]) -> tuple[threading.Thread, list[Any]]:
    """``work`` in a thread with its own app context, so its own session and connection."""
    results: list[Any] = []

    def run() -> None:
        with app.app_context():
            try:
                results.append(work())
            except Exception as error:  # surfaced by the assertion on ``results``
                results.append(error)

    thread = threading.Thread(target=run)
    thread.start()
    return thread, results


def test_two_simultaneous_calls_store_and_emit_once(world: World, emitted: Emitted) -> None:
    trail_id = world.trail_id
    barrier = threading.Barrier(2)

    def work() -> int:
        barrier.wait(WAIT_S)
        return notify_followers(trail_id, NotificationType.STORM_ALERT, "Upozorenje", "same")

    calls = [_in_new_context(world.app, work) for _ in range(2)]
    for thread, _ in calls:
        thread.join(WAIT_S)

    assert sorted(results[0] for _, results in calls) == [0, 2]
    assert world.recipients() == sorted([world.first, world.second])
    assert len(emitted) == 2


def test_a_call_waits_for_an_uncommitted_duplicate_and_skips_it(world: World, emitted: Emitted) -> None:
    trail_id, first = world.trail_id, world.first
    waiting = text(
        "SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock'"
        " AND datname = current_database() AND query ILIKE 'INSERT INTO notifications%'"
    )

    with db.engine.connect() as other:
        transaction = other.begin()
        other.execute(insert(Notification).values(user_id=first, type="storm_alert", message="x", event_key="held"))
        thread, results = _in_new_context(
            world.app, lambda: notify_followers(trail_id, NotificationType.STORM_ALERT, "x", "held")
        )
        deadline = time.monotonic() + WAIT_S
        with db.engine.connect() as monitor:
            while not monitor.scalar(waiting):
                assert time.monotonic() < deadline, "the second call never waited for the first"
                monitor.rollback()
                time.sleep(0.02)
        transaction.commit()
    thread.join(WAIT_S)

    assert results == [1]
    assert world.recipients() == sorted([world.first, world.second])


def test_emit_happens_after_the_commit(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    visible: list[int] = []

    def look_from_another_connection(user_id: int, event: str, payload: dict[str, Any]) -> None:
        with db.engine.connect() as other:
            found = other.execute(select(Notification.id).where(Notification.id == payload["notification"]["id"]))
            visible.append(len(found.all()))

    monkeypatch.setattr(services, "emit_to_user", look_from_another_connection)

    create(world, world.first)
    notify(world)

    assert visible == [1, 1, 1]


def test_emit_failure_keeps_the_rows_and_reaches_the_others(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    attempted: list[int] = []

    def fail(user_id: int, event: str, payload: dict[str, Any]) -> None:
        attempted.append(user_id)
        raise RuntimeError("Upozorenje je tajna")

    monkeypatch.setattr(services, "emit_to_user", fail)

    with caplog.at_level(logging.DEBUG, logger="app"):
        assert notify(world) == 2

    assert sorted(attempted) == sorted([world.first, world.second])
    assert len(world.rows()) == 2
    assert "tajna" not in caplog.text
    assert "Upozorenje" not in caplog.text


def test_offline_follower_sees_the_notification_after_login(
    world: World, emitted: Emitted, integration_client: FlaskClient
) -> None:
    notify(world, payload={"trail_name": "Midžor"})

    response = integration_client.get("/api/notifications", headers=auth(integration_client, world, world.first))

    assert response.status_code == 200
    body = response.get_json()
    assert [item["message"] for item in body["data"]] == ["Upozorenje"]
    assert body["data"][0]["payload"] == {"trail_name": "Midžor"}
    assert "event_key" not in body["data"][0]
    assert body["meta"] == {"page": 1, "per_page": 20, "total": 1, "pages": 1, "unread_count": 1}


def test_someone_elses_notification_is_404_and_stays_unread(
    world: World, emitted: Emitted, integration_client: FlaskClient
) -> None:
    theirs = create(world, world.first)
    headers = auth(integration_client, world, world.bystander)

    for notification_id in (theirs, 2**31 - 1, 2**31):
        response = integration_client.patch(f"/api/notifications/{notification_id}/read", headers=headers)
        assert response.status_code == 404
    assert integration_client.patch("/api/notifications/read-all", headers=headers).get_json()["data"]["updated"] == 0

    assert [(row.is_read, row.read_at) for row in world.rows()] == [(False, None)]
    assert integration_client.get("/api/notifications", headers=headers).get_json()["data"] == []


def test_mark_read_is_idempotent_and_read_all_takes_the_rest(
    world: World, emitted: Emitted, integration_client: FlaskClient
) -> None:
    first_id = create(world, world.first, "a")
    create(world, world.first, "b")
    create(world, world.first, "c")
    create(world, world.second, "a")
    headers = auth(integration_client, world, world.first)
    url = f"/api/notifications/{first_id}/read"

    marked = integration_client.patch(url, headers=headers).get_json()
    again = integration_client.patch(url, headers=headers).get_json()

    assert marked["data"]["is_read"] is True
    assert marked["data"]["read_at"].endswith("Z")
    assert again == marked
    assert marked["meta"] == {"unread_count": 2}
    stored = world.rows()[0].read_at
    integration_client.patch(url, headers=headers)
    assert world.rows()[0].read_at == stored  # to the microsecond

    all_read = integration_client.patch("/api/notifications/read-all", headers=headers).get_json()
    repeated = integration_client.patch("/api/notifications/read-all", headers=headers).get_json()

    assert all_read == {"data": {"updated": 2, "unread_count": 0}}
    assert repeated == {"data": {"updated": 0, "unread_count": 0}}
    assert [row.is_read for row in world.rows() if row.user_id == world.second] == [False]


def test_order_pagination_and_unread_only(world: World, emitted: Emitted, integration_client: FlaskClient) -> None:
    ids = [create(world, world.first, f"key-{number}") for number in range(5)]
    base = datetime(2020, 1, 1, tzinfo=UTC)  # in the past on any clock
    # Explicit times, two of them equal, so that the order does not depend on the clock and the id breaks the tie.
    for notification_id, days in zip(ids, (3, 1, 2, 2, 0), strict=True):
        db.session.execute(
            update(Notification)
            .where(Notification.id == notification_id)
            .values(created_at=base + timedelta(days=days))
        )
    db.session.commit()
    expected = [ids[0], ids[3], ids[2], ids[1], ids[4]]
    headers = auth(integration_client, world, world.first)
    integration_client.patch(f"/api/notifications/{ids[3]}/read", headers=headers)

    def get(query: str) -> Any:
        return integration_client.get(f"/api/notifications?{query}", headers=headers).get_json()

    pages = [get(f"per_page=2&page={page}") for page in (1, 2, 3)]
    unread = get("unread_only=true&per_page=2&page=2")
    beyond = get("page=9")

    assert [item["id"] for page in pages for item in page["data"]] == expected
    assert pages[0]["meta"] == {"page": 1, "per_page": 2, "total": 5, "pages": 3, "unread_count": 4}
    assert [item["id"] for item in unread["data"]] == [ids[1], ids[4]]
    assert unread["meta"] == {"page": 2, "per_page": 2, "total": 4, "pages": 2, "unread_count": 4}
    assert beyond["data"] == []
    count = integration_client.get("/api/notifications/unread-count", headers=headers).get_json()
    assert count == {"data": {"unread_count": 4}}


def test_services_work_outside_a_request(world: World, emitted: Emitted) -> None:
    trail_id = world.trail_id

    thread, results = _in_new_context(
        world.app, lambda: notify_followers(trail_id, NotificationType.STORM_ALERT, "x", "from-worker")
    )
    thread.join(WAIT_S)

    assert results == [2]
