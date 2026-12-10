# Module interfaces

> **Status: DRAFT.** Each owner writes their own section (T-0.7 – T-0.10). Modules talk to each other only through the
> functions and components listed here (CLAUDE.md §5). A change is a PR approved by every affected member.
> Until the real implementation exists, the owner ships a **stub** with the same signature (work-split, "Interfejsi").

<!-- Sections of C1, C2 and C4 are added by their owners. -->

## C3 Nikola

Package paths are under `engine/app/`. All functions are synchronous, are safe to call from the web process, the RQ
worker and the storm worker, and never take ORM objects as arguments (IDs and plain data only).

### Shared types

```python
# engine/app/notifications/types.py
from enum import StrEnum
from typing import Any, TypeAlias

JsonDict: TypeAlias = dict[str, Any]


class NotificationType(StrEnum):
    TRAIL_LOG = "trail_log"        # someone logged a traversal of a followed trail (REQ-34)
    STORM_ALERT = "storm_alert"    # storm expected on a followed trail (REQ-46)


class RealtimeUnavailable(Exception):
    """The Socket.IO message queue (Redis) could not be reached. Never raised by emit_* (they log instead)."""
```

```python
# engine/app/activity/types.py
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FollowedTrail:
    trail_id: int
    name: str
    peak_lat: float          # coordinates of the trail's highest point (REQ-24)
    peak_lon: float
    follower_count: int      # always >= 1
```

### `emit_to_user` / `emit_to_admins` / `emit_to_trail` — `engine/app/realtime/emit.py`

```python
def emit_to_user(user_id: int, event: str, payload: JsonDict) -> None:
    """Emit a Socket.IO event to every open socket of one user (room ``user:{user_id}``).

    Args:
        user_id: target user id.
        event: event name from ``docs/contracts/websocket-events.md`` (e.g. "role_request.reviewed").
        payload: JSON-serialisable dict exactly as documented for that event. ``occurred_at`` is added if missing.

    Returns:
        None. Fire-and-forget: delivery is at most once, offline users get nothing (use notifications for durability).

    Raises:
        ValueError: unknown event name or non-JSON-serialisable payload (programming error, raised before sending).
        Never raises for Redis / Socket.IO failures: they are logged at ERROR level and swallowed, so a failed emit can
        never roll back or fail the caller's already committed work.

    Idempotency: not idempotent; every call sends one event. Call it only after the DB transaction has committed.
    """


def emit_to_admins(event: str, payload: JsonDict) -> None:
    """Emit to room ``admins`` (every socket whose user had role admin at connect). Same rules as ``emit_to_user``."""


def emit_to_trail(trail_id: int, event: str, payload: JsonDict) -> None:
    """Emit to room ``trail:{trail_id}`` (sockets that have the trail page open). Same rules as ``emit_to_user``."""
```

Allowed `event` values are listed in `websocket-events.md` §7; the set is checked in code (no free strings).

**Stub:** each function logs `INFO realtime stub: emit <event> to <room>` with the payload keys only (no personal data) and
returns `None`. It still raises `ValueError` for an unknown event, so callers' tests catch typos early.

### `create_notification` — `engine/app/notifications/services.py`

```python
def create_notification(
    user_id: int,
    type: NotificationType,
    message: str,
    event_key: str,
    *,
    trail_id: int | None = None,
    log_id: int | None = None,
    payload: JsonDict | None = None,
) -> int | None:
    """Store one notification for one user and, if it is new, emit ``notification.created`` to ``user:{user_id}``.

    Args:
        user_id: recipient.
        type: notification type.
        message: human readable text, 1–500 characters (already in its final form; the client does not translate it).
        event_key: idempotency key, unique per recipient (max 200 chars). See "Event keys" below.
        trail_id, log_id: optional references (shown as links in the UI).
        payload: extra JSON data for the UI (default ``{}``).

    Returns:
        The new notification id, or ``None`` if a notification with the same ``(user_id, event_key)`` already exists
        (nothing is written and nothing is emitted).

    Raises:
        ValueError: empty/too long message or event_key, unknown type.
        LookupError: ``user_id`` (or ``trail_id`` / ``log_id`` when given) does not exist.
        sqlalchemy.exc.OperationalError: database unavailable (propagates; the caller's job may retry).

    Idempotency: yes, by ``UNIQUE(user_id, event_key)`` with ``INSERT ... ON CONFLICT DO NOTHING``. Safe to call again
    after a crash or an RQ retry. Commits its own transaction; the emit happens after the commit.
    """
```

**Stub:** logs `INFO notifications stub: create type=<type> user=<id> key=<event_key>` and returns `None`.

### `notify_followers` — `engine/app/notifications/services.py`

```python
def notify_followers(
    trail_id: int,
    type: NotificationType,
    message: str,
    event_key: str,
    *,
    payload: JsonDict | None = None,
    log_id: int | None = None,
    exclude_user_id: int | None = None,
) -> int:
    """Notify every follower of a trail: one stored notification each, then ``notification.created`` to each recipient.

    This is the only entry point for follower notifications in the system (work-split, C3). Offline followers see the
    stored notification on their next login (REQ-48).

    Args:
        trail_id: the followed trail.
        type: ``TRAIL_LOG`` (called by C3 after a new log) or ``STORM_ALERT`` (called by C4's storm worker).
        message: final text, 1–500 chars, same for every follower.
        event_key: idempotency key, the same for every follower of this event (uniqueness is per user).
        payload: extra JSON for the UI.
        log_id: set for ``TRAIL_LOG``.
        exclude_user_id: a follower who must not be notified (the user who logged the traversal).

    Returns:
        Number of notifications actually created (0 when there are no followers or every follower already had it).

    Raises:
        ValueError: invalid arguments (as in ``create_notification``).
        LookupError: the trail does not exist.
        sqlalchemy.exc.OperationalError: database unavailable.

    Idempotency: yes. All rows are written in one ``INSERT ... SELECT ... ON CONFLICT (user_id, event_key) DO NOTHING
    RETURNING`` statement, committed, then emitted only for the returned rows. A second call with the same ``event_key``
    writes and emits nothing.
    """
```

**Stub:** logs `INFO notifications stub: notify followers trail=<id> type=<type> key=<event_key>` and returns `0`.

#### Event keys

| Type | `event_key` | Built by |
|---|---|---|
| `trail_log` | `trail_log:{log_id}` | C3 |
| `storm_alert` | `storm:{trail_id}:{event_type}:{YYYY-MM-DD}` — UTC date when the storm starts | C4 (same identity as the Redis dedupe key `storm:sent:{trail_id}:{event_type}:{date}`, decision W1) |

### `get_followed_trails` — `engine/app/activity/services.py`

```python
def get_followed_trails() -> list[FollowedTrail]:
    """Return every trail that has at least one follower, with its peak coordinates (for the storm worker, REQ-45).

    Returns:
        List ordered by ``trail_id``; empty list when nobody follows anything. Coordinates are returned as stored
        (not rounded); grouping by rounded coordinates is the caller's job (C4).

    Raises:
        sqlalchemy.exc.OperationalError: database unavailable (the storm worker skips the cycle).

    Idempotency: read-only.
    """
```

**Stub:** returns `[]` and logs at DEBUG.

### React components — `client/src/features/activity/`

```tsx
// TrailLogs.tsx — list of traversals of one trail, the trail record and the "log a traversal" form (REQ-28 – REQ-31).
export interface TrailLogsProps {
  trailId: number;
}
export function TrailLogs({ trailId }: TrailLogsProps): JSX.Element;

// FollowButton.tsx — follow / unfollow toggle for the current user (REQ-33).
export interface FollowButtonProps {
  trailId: number;
}
export function FollowButton({ trailId }: FollowButtonProps): JSX.Element;
```

- Both fetch their own data through the shared Axios instance (C2) and handle their own loading, empty and error states;
  the trail page (C2) only passes `trailId`.
- `TrailLogs` subscribes to `trail:{trailId}` through `SocketContext` and refreshes on `trail.log.created`.
- Exported from `client/src/features/activity/index.ts`.
- **Stub:** `TrailLogs` renders `<section data-testid="trail-logs">Traversal log coming soon</section>`;
  `FollowButton` renders a disabled `<button>Follow</button>`. Same props.

> OPEN: `JSX.Element` vs `React.ReactElement` return type follows whatever C2 sets in the React skeleton (T-0.6).

### Functions C3 expects from other members (expected, owner confirms)

All of these are **expected, owner confirms**. Signatures are C3's assumptions until the owner writes them in their section.

| Owner | Function | Assumed signature | C3 uses it for |
|---|---|---|---|
| C1 | `verify_socket_token` | `def verify_socket_token(token: str) -> AuthenticatedUser \| None` where `AuthenticatedUser` has `id: int`, `role: Literal["hiker", "author", "admin"]`. Returns `None` for missing, invalid, expired, blacklisted token or deleted user; raises only if Redis/DB is down (C3 then refuses the connection). | Socket handshake (`websocket-events.md` §3) |
| C1 | `upload_image` | `def upload_image(file: werkzeug.datastructures.FileStorage) -> str` returns the image URL; raises a validation error mapped to 413 / 415 / 422 (conventions §3). | Optional image on a traversal log (REQ-28) |
| C1 | `delete_image` | `def delete_image(url: str) -> None`, idempotent. | Removing a log's image when the log is deleted or the image replaced (not in work-split; needed because images are in the DB, decision O3) |
| C1 | `@login_required`, `@role_required(role)` | decorators; current user available as `get_current_user() -> AuthenticatedUser` | Every C3 endpoint |
| C2 | `get_top_authors` | `def get_top_authors(limit: int) -> list[TopAuthor]`, `TopAuthor` = `author_id: int, first_name: str, last_name: str, avg_rating: float, rating_count: int`; ordered per decision O2; cached. | PDF report (REQ-56) |
| C2 | `get_author_stats` | `def get_author_stats(author_id: int) -> AuthorStats \| None`, `AuthorStats` = `trail_count: int, avg_rating: float \| None, rating_count: int, trails: list[TrailSummary]`; `None` if the user is not an author. | Author profile (REQ-54) |
| C2 | trail columns (read-only, `db-schema.md`) | `trails.id`, `trails.name`, `trails.author_id`, `trails.massif_id`, `trails.peak_elevation_m`, `trails.peak_lat`, `trails.peak_lon`; `massifs.id`, `massifs.name` | Record, highest summit, most visited massif, `get_followed_trails` |
| C4 | `get_redis` | `def get_redis() -> redis.Redis` | Socket.IO message queue URL check, report status |
| C4 | `get_queue` | `def get_queue(name: str = "default") -> rq.Queue` | Enqueue the PDF job |
| C4 | config | `REDIS_URL`, `REPORT_TTL_HOURS` (default 24), `PDF_FONT_PATH` in `config.py` | Socket.IO, reports |

> OPEN: who deletes expired reports? Plan rada: the storm worker cycle. Proposal: C3 exposes
> `purge_expired_reports() -> int` and C4's storm worker calls it once per cycle. C4 confirms.
