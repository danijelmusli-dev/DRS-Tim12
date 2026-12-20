"""End to end: a real server process, real WebSocket clients, emits from other processes (T-1.8 acceptance)."""

import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Final

import pytest
import socketio  # type: ignore[import-untyped]
from flask import Flask
from sqlalchemy import delete, inspect, text

from app.extensions import db
from app.infra.queue import get_queue
from app.infra.redis import get_redis
from app.realtime.emit import disconnect_user, emit_to_admins, emit_to_trail, emit_to_user
from app.realtime.events import SERVER_EVENTS
from app.realtime.trails import MAX_TRAIL_ID
from app.trails.models import Massif, Trail
from app.trails.types import Difficulty, Season, StartTimeOfDay, TrailType
from app.users.models import User
from app.users.schemas import NewUser
from app.users.services import create_user
from tests.realtime.realtime_jobs import emit_from_worker

pytestmark = pytest.mark.integration

ENGINE_DIR: Final = Path(__file__).resolve().parents[2]
TIMEOUT_S: Final = 15
REFUSAL: Final = {
    "message": "Authentication required.",
    "data": {"code": "UNAUTHORIZED", "message": "Authentication required."},
}
END: Final = "end-of-test-marker"


def wait_until(condition: Callable[[], bool], what: str) -> None:
    deadline = time.monotonic() + TIMEOUT_S
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError(f"Timed out waiting for {what}")
        time.sleep(0.02)


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _process_env(app: Flask, origin: str = "http://localhost:5173") -> dict[str, str]:
    return {
        **os.environ,
        "DATABASE_URL": app.config["SQLALCHEMY_DATABASE_URI"],
        "REDIS_URL": app.config["REDIS_URL"],
        "JWT_SECRET_KEY": app.config["JWT_SECRET_KEY"],
        "CORS_ORIGINS": origin,
        "SOCKETIO_ASYNC_MODE": "gevent",
    }


@pytest.fixture
def trail_ids(integration_app: Flask) -> Iterator[list[int]]:
    """Ids of two real trails. Works on an empty test database and on one that already has the migrated tables."""
    existing = set(inspect(db.engine).get_table_names())
    missing = [db.metadata.tables[name] for name in ("users", "massifs", "trails") if name not in existing]
    db.metadata.create_all(db.engine, tables=missing)
    author = User(
        first_name="Ana",
        last_name="Jović",
        email="realtime-test@example.com",
        password_hash="not-a-hash",
        birth_date=date(1990, 1, 1),
        gender="female",
        country="Srbija",
        street="Ulica",
        street_number="1",
        role="author",
    )
    massif = Massif(name="Realtime test massif")
    try:
        db.session.add_all([author, massif])
        db.session.flush()
        trails = [_trail(author.id, massif, f"Trail {number}") for number in (1, 2)]
        db.session.add_all(trails)
        db.session.commit()
        yield [trail.id for trail in trails]
    finally:
        db.session.rollback()
        db.session.execute(delete(User).where(User.email == "realtime-test@example.com"))  # cascades to the trails
        db.session.execute(delete(Massif).where(Massif.name == "Realtime test massif"))
        db.session.commit()
        db.metadata.drop_all(db.engine, tables=missing)


def _trail(author_id: int, massif: Massif, name: str) -> Trail:
    return Trail(
        author_id=author_id,
        massif=massif,
        name=name,
        trail_type=TrailType.SUMMIT,
        length_km=Decimal("14.2"),
        ascent_m=980,
        peak_elevation_m=2169,
        peak_lat=43.3953,
        peak_lon=22.6783,
        season=Season.SUMMER,
        start_time_of_day=StartTimeOfDay.MORNING,
        duration_min=360,
        difficulty=Difficulty.HARD,
        group_size=4,
        equipment="Cipele",
    )


@pytest.fixture
def server_log(tmp_path: Path) -> Path:
    return tmp_path / "server.log"


@contextmanager
def _running_server(app: Flask, server_log: Path, *flags: str) -> Iterator[str]:
    port = _free_port()
    url = f"http://127.0.0.1:{port}"
    with server_log.open("w") as log:
        process = subprocess.Popen(  # noqa: S603 (our own test server)
            [sys.executable, "-m", "tests.realtime.realtime_server", str(port), *flags],
            cwd=ENGINE_DIR,
            # websocket-client always sends the server's own address as Origin, so that is the allowed one.
            env=_process_env(app, origin=url),
            stdout=log,
            stderr=subprocess.STDOUT,
        )

        def is_up() -> bool:
            assert process.poll() is None, server_log.read_text()
            try:
                with urllib.request.urlopen(f"{url}/api/health", timeout=1) as response:  # noqa: S310 (localhost)
                    return bool(response.status == 200)
            except OSError:
                return False

        try:
            wait_until(is_up, "the server")
            yield url
        finally:
            process.terminate()
            process.wait(TIMEOUT_S)


@pytest.fixture
def server(integration_app: Flask, trail_ids: list[int], server_log: Path) -> Iterator[str]:
    with _running_server(integration_app, server_log) as url:
        yield url


class Listener:
    def __init__(self, url: str, auth: Any) -> None:
        self.client = socketio.Client(reconnection=False)
        self.events: list[tuple[str, dict[str, Any]]] = []
        self.dropped = threading.Event()
        for event in SERVER_EVENTS:
            self.client.on(event, self._recorder(event))
        self.client.on("disconnect", lambda *_: self.dropped.set())
        self.client.connect(url, auth=auth, transports=["websocket"], wait_timeout=TIMEOUT_S)

    def _recorder(self, event: str) -> Callable[[dict[str, Any]], None]:
        return lambda payload: self.events.append((event, payload))

    def tags(self) -> list[Any]:
        return [payload.get("tag") for _, payload in self.events]

    def call(self, event: str, trail_id: Any) -> Any:
        return self.client.call(event, {"trail_id": trail_id}, timeout=TIMEOUT_S)


Connect = Callable[..., Listener]


@pytest.fixture
def connect(server: str) -> Iterator[Connect]:
    opened: list[Listener] = []

    def open_listener(user_id: int, role: str = "hiker") -> Listener:
        listener = Listener(server, {"token": f"test:{user_id}:{role}"})
        opened.append(listener)
        return listener

    yield open_listener
    for listener in opened:
        listener.client.disconnect()


def assert_received(expected: dict[Listener, list[str]], user_ids: list[int]) -> None:
    """Each listener got exactly its expected tags.

    A marker is sent to every listener last: the queue keeps the order, so whatever should not have arrived would
    already be there when the marker is. No fixed sleep is needed to prove that something was not delivered.
    """
    for user_id in user_ids:
        emit_to_user(user_id, "notification.created", {"tag": END})
    for listener, tags in expected.items():
        wait_until(lambda: END in listener.tags(), "the end marker")  # noqa: B023 (called before the loop moves on)
        assert listener.tags()[:-1] == tags


@pytest.mark.parametrize(
    "auth",
    [None, {}, {"token": "forged"}, {"token": "unavailable"}, "test:1:hiker"],
    ids=["no-auth", "no-token", "rejected", "check-unavailable", "not-an-object"],
)
def test_refused_connection_gets_the_documented_error(server: str, auth: Any) -> None:
    client = socketio.Client(reconnection=False)
    errors: list[Any] = []
    client.on("connect_error", errors.append)

    with pytest.raises(socketio.exceptions.ConnectionError):
        client.connect(server, auth=auth, transports=["websocket"], wait_timeout=TIMEOUT_S)

    assert errors == [REFUSAL]


def test_only_admins_are_in_the_admins_room(connect: Connect) -> None:
    hiker, admin = connect(1), connect(2, "admin")

    emit_to_admins("role_request.created", {"tag": "for-admins"})

    assert_received({hiker: [], admin: ["for-admins"]}, [1, 2])


@pytest.mark.parametrize("with_app", [False, True], ids=["without-create_app", "with-create_app"])
def test_emit_from_a_separate_process_reaches_only_its_user(
    integration_app: Flask, connect: Connect, with_app: bool
) -> None:
    first_tab, second_tab, other = connect(1), connect(1), connect(2)
    setup = "from app.factory import create_app; create_app().app_context().push(); " if with_app else ""
    code = f"{setup}from app.realtime.emit import emit_to_user; emit_to_user(1, 'notification.created', {{'tag': 'x'}})"

    command = [sys.executable, "-c", code]
    subprocess.run(command, cwd=ENGINE_DIR, env=_process_env(integration_app), check=True, timeout=60)  # noqa: S603

    wait_until(lambda: "x" in first_tab.tags() and "x" in second_tab.tags(), "the event from the other process")
    assert_received({first_tab: ["x"], second_tab: ["x"], other: []}, [1, 2])
    assert first_tab.events[0][1]["occurred_at"].endswith("Z")


@pytest.mark.skipif(sys.platform == "win32", reason="the RQ worker forks; CI and the containers run Linux")
def test_emit_from_a_real_rq_worker(integration_app: Flask, connect: Connect) -> None:
    target, other = connect(1), connect(2)
    job = get_queue().enqueue(emit_from_worker, 1, 3)

    worker = [sys.executable, "-c", "from rq.cli import main; main()", "worker", "--burst"]
    subprocess.run(  # noqa: S603 (our own worker)
        [*worker, "--url", integration_app.config["REDIS_URL"], "default"],
        cwd=ENGINE_DIR,
        env=_process_env(integration_app),
        check=True,
        timeout=60,
    )

    assert job.get_status(refresh=True) == "finished"
    wait_until(lambda: "from-rq" in target.tags(), "the event from the RQ worker")
    assert target.events[0][1]["trail_id"] == 3
    assert_received({target: ["from-rq"], other: []}, [1, 2])


def test_trail_events_reach_only_subscribers(connect: Connect, trail_ids: list[int]) -> None:
    viewer, other = connect(1), connect(2)
    watched, unwatched = trail_ids

    assert viewer.call("trail.subscribe", watched) == {"ok": True}
    assert other.call("trail.subscribe", unwatched) == {"ok": True}
    emit_to_trail(watched, "storm.alert", {"tag": "while-subscribed"})
    wait_until(lambda: "while-subscribed" in viewer.tags(), "the trail event")
    assert viewer.call("trail.unsubscribe", watched) == {"ok": True}
    emit_to_trail(watched, "storm.alert", {"tag": "after-unsubscribe"})

    assert_received({viewer: ["while-subscribed"], other: []}, [1, 2])


def test_subscribe_acks(connect: Connect, trail_ids: list[int]) -> None:
    client = connect(1)

    assert client.call("trail.subscribe", MAX_TRAIL_ID)["error"]["code"] == "NOT_FOUND"
    assert client.call("trail.subscribe", 10**12)["error"]["code"] == "NOT_FOUND"
    assert client.call("trail.subscribe", True)["error"]["code"] == "VALIDATION_ERROR"
    get_redis().set("revoked:test:1:hiker", "1", ex=60)
    assert client.call("trail.subscribe", trail_ids[0])["error"]["code"] == "UNAUTHORIZED"


def test_subscribe_survives_a_database_failure(connect: Connect, trail_ids: list[int]) -> None:
    client = connect(1)
    db.session.execute(text("ALTER TABLE trails RENAME TO trails_away"))
    db.session.commit()
    try:
        assert client.call("trail.subscribe", trail_ids[0])["error"]["code"] == "SERVICE_UNAVAILABLE"
    finally:
        db.session.execute(text("ALTER TABLE trails_away RENAME TO trails"))
        db.session.commit()

    assert client.client.connected
    assert client.call("trail.subscribe", trail_ids[0]) == {"ok": True}


def test_client_cannot_put_itself_into_a_server_room(connect: Connect) -> None:
    intruder, victim = connect(1), connect(2, "admin")

    for event in ("join", "join_room", "subscribe", "_server.disconnect"):
        intruder.client.emit(event, {"room": "admins"})
    assert intruder.call("trail.subscribe", "admins")["error"]["code"] == "VALIDATION_ERROR"
    emit_to_admins("role_request.created", {"tag": "admin-only"})
    emit_to_user(2, "notification.created", {"tag": "private"})

    assert_received({intruder: [], victim: ["admin-only", "private"]}, [1, 2])


@pytest.mark.parametrize("caller", ["another-process", "web-process"])
def test_disconnect_user_closes_every_socket_of_that_user_only(server: str, connect: Connect, caller: str) -> None:
    first_tab, second_tab, other = connect(1), connect(1), connect(2)

    if caller == "web-process":
        request = urllib.request.Request(f"{server}/test/disconnect/1", method="POST")  # noqa: S310 (localhost)
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310
            assert response.status == 204
    else:
        disconnect_user(1)

    assert first_tab.dropped.wait(TIMEOUT_S)
    assert second_tab.dropped.wait(TIMEOUT_S)
    assert_received({other: []}, [2])
    assert other.client.connected
    disconnect_user(1)  # nobody left: still fine


def test_tokens_never_reach_the_server_log(connect: Connect, trail_ids: list[int], server_log: Path) -> None:
    client = connect(31337, "admin")
    client.call("trail.subscribe", trail_ids[0])

    assert "test:31337" not in server_log.read_text()


LOGIN_EMAIL: Final = "realtime-login@example.com"
LOGIN_PASSWORD: Final = "Secret123"


@pytest.fixture
def account_id(trail_ids: list[int]) -> Iterator[int]:
    """A real account that can log in (``trail_ids`` made sure the ``users`` table exists)."""
    new_user = NewUser(
        first_name="Marko",
        last_name="Marković",
        email=LOGIN_EMAIL,
        password=LOGIN_PASSWORD,
        birth_date=date(1994, 5, 17),
        gender="male",
        country="Srbija",
        street="Ulica",
        street_number="1",
    )
    yield create_user(new_user).id
    db.session.rollback()
    db.session.execute(delete(User).where(User.email == LOGIN_EMAIL))
    db.session.commit()


def _post(url: str, body: dict[str, str] | None = None, token: str | None = None) -> Any:
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")  # noqa: S310 (localhost)
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310
        content = response.read()
    return json.loads(content) if content else None


def test_real_login_and_logout(integration_app: Flask, trail_ids: list[int], account_id: int, server_log: Path) -> None:
    """No fake token check: log in, connect, get an event, log out, and the token no longer works (REQ-11)."""
    with _running_server(integration_app, server_log, "--real-auth") as url:
        login = _post(f"{url}/api/auth/login", {"email": LOGIN_EMAIL, "password": LOGIN_PASSWORD})
        auth = {"token": login["data"]["access_token"]}
        listener = Listener(url, auth)
        try:
            assert listener.call("trail.subscribe", trail_ids[0]) == {"ok": True}
            emit_to_user(account_id, "notification.created", {"tag": "for-me"})
            wait_until(lambda: listener.tags() == ["for-me"], "the event for the logged-in user")

            _post(f"{url}/api/auth/logout", token=auth["token"])

            assert listener.call("trail.subscribe", trail_ids[1])["error"]["code"] == "UNAUTHORIZED"
            with pytest.raises(socketio.exceptions.ConnectionError):
                Listener(url, auth)
        finally:
            listener.client.disconnect()
    assert auth["token"] not in server_log.read_text()
