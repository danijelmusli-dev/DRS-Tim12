"""The notification the followers get when somebody logs a traversal (REQ-34, REQ-48; T-2.11)."""

from typing import Any

import pytest
from flask.testing import FlaskClient
from sqlalchemy import func, text

from app.activity import services
from app.activity.models import TrailLog
from app.extensions import db
from app.notifications.models import Notification
from tests.activity.conftest import Headers, log_body, post_log, user_id_of
from tests.auth.conftest import bearer, log_in

pytestmark = pytest.mark.integration

ANA = "ana@example.com"  # follows, is "online"
BOJAN = "bojan@example.com"  # follows, is "offline"
CANA = "cana@example.com"  # does not follow
DEJAN = "dejan@example.com"  # logs the traversals
Sent = list[tuple[int, str, dict[str, Any]]]


@pytest.fixture
def people(client: FlaskClient, headers_for: Headers, trail_id: int) -> dict[str, dict[str, str]]:
    """Ana and Bojan follow the trail; Cana and Dejan do not."""
    headers = {email: headers_for("hiker", email) for email in (ANA, BOJAN, CANA, DEJAN)}
    for email in (ANA, BOJAN):
        assert client.put(f"/api/trails/{trail_id}/follow", headers=headers[email]).status_code == 200
    return headers


@pytest.fixture
def emitted(monkeypatch: pytest.MonkeyPatch) -> Sent:
    calls: Sent = []
    monkeypatch.setattr(
        services, "emit_to_trail", lambda trail_id, event, payload: calls.append((trail_id, event, payload))
    )
    return calls


def _notifications_of(email: str) -> list[Notification]:
    db.session.expire_all()
    return list(db.session.scalars(db.select(Notification).where(Notification.user_id == user_id_of(email))))


def _total() -> int:
    return db.session.scalar(db.select(func.count()).select_from(Notification)) or 0


def test_every_follower_gets_exactly_one_notification_with_the_documented_payload(
    client: FlaskClient, people: dict[str, dict[str, str]], trail_id: int
) -> None:
    created = post_log(client, people[DEJAN], trail_id, duration_hours=4, duration_minutes=5)["data"]
    for email in (ANA, BOJAN):
        (notification,) = _notifications_of(email)
        assert notification.type == "trail_log"
        assert notification.trail_id == trail_id
        assert notification.log_id == created["id"]
        assert notification.event_key == f"trail_log:{created['id']}"
        assert notification.is_read is False
        assert notification.message == "Novi prelazak staze „Uspon na Midžor“: Marko Marković, 4 h 5 min."
        assert notification.payload == {
            "trail_name": "Uspon na Midžor",
            "log_id": created["id"],
            "logged_by": {"id": user_id_of(DEJAN), "first_name": "Marko", "last_name": "Marković"},
            "duration_min": 245,
        }
    assert _total() == 2


def test_somebody_who_does_not_follow_and_the_one_who_logged_get_nothing(
    client: FlaskClient, people: dict[str, dict[str, str]], trail_id: int
) -> None:
    post_log(client, people[DEJAN], trail_id)
    assert _notifications_of(CANA) == []
    assert _notifications_of(DEJAN) == []


def test_the_one_who_logged_gets_nothing_even_when_following_the_trail(
    client: FlaskClient, people: dict[str, dict[str, str]], trail_id: int
) -> None:
    post_log(client, people[ANA], trail_id)  # Ana follows the trail and logs a traversal herself
    assert _notifications_of(ANA) == []
    assert len(_notifications_of(BOJAN)) == 1


def test_an_offline_follower_sees_the_notification_after_logging_in(
    client: FlaskClient, people: dict[str, dict[str, str]], trail_id: int
) -> None:
    post_log(client, people[DEJAN], trail_id)  # Bojan has no connection and no token in use
    later = bearer(log_in(client, BOJAN))
    response = client.get("/api/notifications", headers=later).get_json()
    assert response["meta"]["unread_count"] == 1
    assert [item["type"] for item in response["data"]] == ["trail_log"]
    assert response["data"][0]["message"].startswith("Novi prelazak staze „Uspon na Midžor“")
    assert client.get("/api/notifications/unread-count", headers=later).get_json()["data"] == {"unread_count": 1}


def test_after_unfollowing_the_next_log_creates_no_notification_and_the_old_one_stays(
    client: FlaskClient, people: dict[str, dict[str, str]], trail_id: int
) -> None:
    post_log(client, people[DEJAN], trail_id)
    client.delete(f"/api/trails/{trail_id}/follow", headers=people[BOJAN])
    post_log(client, people[DEJAN], trail_id)
    assert len(_notifications_of(BOJAN)) == 1  # the old one stays
    assert len(_notifications_of(ANA)) == 2


def test_editing_and_deleting_a_log_send_no_notification(
    client: FlaskClient, people: dict[str, dict[str, str]], trail_id: int
) -> None:
    log_id = post_log(client, people[DEJAN], trail_id)["data"]["id"]
    before = _total()
    assert (
        client.patch(f"/api/logs/{log_id}", json={"weather_condition": "fog"}, headers=people[DEJAN]).status_code == 200
    )
    assert client.delete(f"/api/logs/{log_id}", headers=people[DEJAN]).status_code == 204
    assert _total() == before
    assert all(notification.log_id is None for notification in db.session.scalars(db.select(Notification)))


def test_a_trail_nobody_follows_creates_no_notification(
    client: FlaskClient, headers_for: Headers, trail_id: int
) -> None:
    post_log(client, headers_for("hiker", DEJAN), trail_id)
    assert _total() == 0


# ----- failures after the commit -----


def test_a_failing_notify_followers_still_gives_201_and_the_event(
    client: FlaskClient,
    people: dict[str, dict[str, str]],
    trail_id: int,
    emitted: Sent,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(*_args: Any, **_kwargs: Any) -> int:
        raise RuntimeError("redis is down")

    monkeypatch.setattr(services, "notify_followers", broken)
    response = client.post(f"/api/trails/{trail_id}/logs", json=log_body(), headers=people[DEJAN])
    assert response.status_code == 201
    assert db.session.query(TrailLog).count() == 1
    assert [event for _, event, _ in emitted] == ["trail.log.created"]
    assert _total() == 0
    # the session is still usable: the next request works and notifies as usual
    monkeypatch.undo()
    monkeypatch.setattr(services, "emit_to_trail", lambda *_args: None)
    post_log(client, people[DEJAN], trail_id)
    assert _total() == 2


def test_a_log_deleted_before_the_notification_is_written_is_still_201(
    client: FlaskClient,
    people: dict[str, dict[str, str]],
    trail_id: int,
    emitted: Sent,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def vanished(*_args: Any, **_kwargs: Any) -> int:
        raise LookupError("The log of this notification does not exist")

    monkeypatch.setattr(services, "notify_followers", vanished)
    assert client.post(f"/api/trails/{trail_id}/logs", json=log_body(), headers=people[DEJAN]).status_code == 201
    assert len(emitted) == 1


def test_a_failing_event_does_not_stop_the_notifications(
    client: FlaskClient, people: dict[str, dict[str, str]], trail_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("socket queue is down")

    monkeypatch.setattr(services, "emit_to_trail", broken)
    assert client.post(f"/api/trails/{trail_id}/logs", json=log_body(), headers=people[DEJAN]).status_code == 201
    assert len(_notifications_of(ANA)) == 1
    assert len(_notifications_of(BOJAN)) == 1


def test_the_failure_is_logged_without_personal_data(
    client: FlaskClient,
    people: dict[str, dict[str, str]],
    trail_id: int,
    emitted: Sent,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def broken(*_args: Any, **_kwargs: Any) -> int:
        raise RuntimeError("secret-token-123 Marko Marković")

    monkeypatch.setattr(services, "notify_followers", broken)
    client.post(f"/api/trails/{trail_id}/logs", json=log_body(), headers=people[DEJAN])
    assert "Could not notify the followers" in caplog.text
    assert "RuntimeError" in caplog.text
    assert "secret-token-123" not in caplog.text
    assert "Marković" not in caplog.text


# ----- the longest names -----


def test_the_longest_allowed_names_still_fit_in_a_message(
    client: FlaskClient, people: dict[str, dict[str, str]], trail_id: int
) -> None:
    long_name = "Ž" * 50
    db.session.execute(
        text("UPDATE users SET first_name = :name, last_name = :name WHERE email = :email"),
        {"name": long_name, "email": DEJAN},
    )
    db.session.execute(text("UPDATE trails SET name = :name WHERE id = :id"), {"name": "Š" * 150, "id": trail_id})
    db.session.commit()
    post_log(client, people[DEJAN], trail_id, duration_hours=167, duration_minutes=59)
    (notification,) = _notifications_of(ANA)
    assert len(notification.message) <= 500
    assert long_name in notification.message
    assert "Š" * 150 in notification.message  # it fits whole: no cut needed
