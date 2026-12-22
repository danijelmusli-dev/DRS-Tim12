"""The ``trail.log.created`` event and the failures that must not reach the client (REQ-30, REQ-31; T-2.10)."""

import json
import time
from typing import Any

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import text

from app.activity import services
from app.activity.models import TrailLog
from app.extensions import db
from app.infra.redis import get_redis
from app.realtime import emit
from tests.activity.conftest import Headers, log_body, user_id_of

pytestmark = pytest.mark.integration

ANA = "ana@example.com"
Sent = list[tuple[int, str, dict[str, Any]]]


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> Sent:
    """Replaces the emit helper; records the call and whether the log was already visible to other connections."""
    calls: Sent = []

    def record(trail_id: int, event: str, payload: dict[str, Any]) -> None:
        with db.engine.connect() as other_connection:  # a different connection sees only committed rows
            visible = other_connection.execute(text("SELECT count(*) FROM trail_logs")).scalar_one()
        calls.append((trail_id, event, {**payload, "_committed_logs": visible}))

    monkeypatch.setattr(services, "emit_to_trail", record)
    return calls


def test_the_event_has_the_documented_payload_and_goes_to_the_trail_room_after_the_commit(
    client: FlaskClient, headers_for: Headers, trail_id: int, sent: Sent
) -> None:
    response = client.post(
        f"/api/trails/{trail_id}/logs", json=log_body(distance_km=14.25), headers=headers_for("hiker", ANA)
    )
    log = response.get_json()["data"]
    assert len(sent) == 1
    room_trail, event_name, payload = sent[0]
    assert (room_trail, event_name) == (trail_id, "trail.log.created")
    assert payload.pop("_committed_logs") == 1  # the row was committed before the emit
    assert payload == {
        "trail_id": trail_id,
        "log": {
            "id": log["id"],
            "user": {"id": user_id_of(ANA), "first_name": "Marko", "last_name": "Marković"},
            "traversed_on": log["traversed_on"],
            "duration_min": 245,
            "distance_km": 14.25,
            "weather_condition": "snow",
            "image_url": None,
            "created_at": log["created_at"],
        },
        "is_new_record": True,
        "occurred_at": log["created_at"],
    }
    assert isinstance(payload["log"]["distance_km"], float)
    json.dumps(payload)  # serialisable as it is


def test_the_event_says_when_the_log_is_not_a_record(
    client: FlaskClient, headers_for: Headers, trail_id: int, sent: Sent
) -> None:
    headers = headers_for("hiker", ANA)
    client.post(f"/api/trails/{trail_id}/logs", json=log_body(duration_hours=1), headers=headers)
    client.post(f"/api/trails/{trail_id}/logs", json=log_body(duration_hours=2), headers=headers)
    assert [payload["is_new_record"] for _, _, payload in sent] == [True, False]


def test_no_event_for_a_failed_create_or_for_edits_and_deletes(
    client: FlaskClient, headers_for: Headers, trail_id: int, sent: Sent
) -> None:
    headers = headers_for("hiker", ANA)
    assert client.post(f"/api/trails/{trail_id}/logs", json=log_body(distance_km=0), headers=headers).status_code == 422
    assert client.post("/api/trails/999999/logs", json=log_body(), headers=headers).status_code == 404
    assert sent == []
    log_id = client.post(f"/api/trails/{trail_id}/logs", json=log_body(), headers=headers).get_json()["data"]["id"]
    sent.clear()
    client.patch(f"/api/logs/{log_id}", json={"weather_condition": "fog"}, headers=headers)
    client.delete(f"/api/logs/{log_id}", headers=headers)
    assert sent == []  # edits and deletes send no event in this version (websocket-events.md §5.3)


def test_a_failing_emit_does_not_fail_the_request(
    client: FlaskClient, headers_for: Headers, trail_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("redis is down")

    monkeypatch.setattr(services, "emit_to_trail", broken)
    response = client.post(f"/api/trails/{trail_id}/logs", json=log_body(), headers=headers_for("hiker", ANA))
    assert response.status_code == 201
    assert db.session.query(TrailLog).count() == 1


def test_a_failing_record_check_after_the_commit_does_not_fail_the_request(
    client: FlaskClient, headers_for: Headers, trail_id: int, sent: Sent, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(_trail_id: int) -> int:
        raise RuntimeError("database hiccup")

    monkeypatch.setattr(services, "_record_id", broken)
    response = client.post(f"/api/trails/{trail_id}/logs", json=log_body(), headers=headers_for("hiker", ANA))
    assert response.status_code == 201
    assert response.get_json()["meta"] == {"is_new_record": False}
    assert len(sent) == 1  # the viewers are still told about the new log
    assert db.session.query(TrailLog).count() == 1


def test_with_an_unreachable_redis_the_log_is_still_created(
    logs_db: Flask, client: FlaskClient, headers_for: Headers, trail_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    headers = headers_for("hiker", ANA)
    unreachable = emit._queue_only_socketio("redis://127.0.0.1:1/15")
    used: list[bool] = []

    def sender() -> Any:  # always the queue-only publisher, whatever other tests did to the app's socketio
        used.append(True)
        return unreachable

    monkeypatch.setattr(emit, "_sender", sender)
    started = time.monotonic()
    response = client.post(f"/api/trails/{trail_id}/logs", json=log_body(), headers=headers)
    assert response.status_code == 201
    assert used == [True]  # the publish really went to the unreachable Redis
    assert time.monotonic() - started < 15
    assert db.session.query(TrailLog).count() == 1


def test_the_real_emit_publishes_to_the_message_queue(
    logs_db: Flask, client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    """No monkeypatching: the event reaches the Redis channel the web server delivers from (websocket-events.md §2)."""
    headers = headers_for("hiker", ANA)
    pubsub = get_redis().pubsub()
    pubsub.subscribe("socketio")
    try:
        pubsub.get_message(timeout=1)  # the subscribe confirmation
        assert client.post(f"/api/trails/{trail_id}/logs", json=log_body(), headers=headers).status_code == 201
        message = pubsub.get_message(timeout=5)
    finally:
        pubsub.close()
    assert message is not None
    assert message["type"] == "message"
    data = message["data"]
    data = data.decode("latin-1") if isinstance(data, bytes) else data
    assert "trail.log.created" in data
    assert f"trail:{trail_id}" in data
