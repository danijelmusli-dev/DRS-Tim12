# Module interfaces

> **Status: DRAFT.** Each owner writes their own section (T-0.7 – T-0.10). Modules talk to each other only through the
> functions and components listed here (CLAUDE.md §5). A change is a PR approved by every affected member.
> Until the real implementation exists, the owner ships a **stub** with the same signature (work-split, "Interfejsi").

<!-- Section of C2 is added by its owner. -->

## C1 Musli

Package paths are under `engine/app/` (client: `client/src/`). Errors are the shared `ApiError` subclasses from
`app.common.errors`, so the global handler maps them to the status codes in `conventions.md` §3.

### Shared types — `engine/app/auth/types.py`

```python
from dataclasses import dataclass
from typing import Literal

Role = Literal["hiker", "author", "admin"]


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    id: int
    role: Role          # read from the database on every request, never from the token
```

### `@login_required`, `@role_required`, `get_current_user` — `engine/app/auth/decorators.py`

```python
def login_required(view: Callable[P, R]) -> Callable[P, R]:
    """Allow the request only with a valid access token of an existing user.

    Checks, in this order: ``Authorization: Bearer`` header present, signature and expiry, ``jti`` not in
    ``auth:blacklist:{jti}``, user row exists. Stores the user for ``get_current_user()``.

    Raises:
        Unauthorized (401): any of the checks fails (one generic message, the reason only goes to the log).
        ServiceUnavailable (503): Redis or the database is unreachable (fail closed).
    """


def role_required(*roles: Role) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Like ``login_required`` and additionally the database role must be one of ``roles``.

    Roles do not imply each other: ``@role_required("author")`` rejects an admin; write ``("author", "admin")`` to allow both.

    Raises:
        Unauthorized (401): as in ``login_required``.
        Forbidden (403): logged in with another role.
    """


def get_current_user() -> AuthenticatedUser:
    """The user authenticated by the decorator of the current request.

    Raises:
        RuntimeError: called outside a decorated view (programming error).
    """
```

Ownership checks (e.g. "only the author of this trail") stay in the module that owns the resource; they compare
`get_current_user().id` with their own data.

**Implemented (T-1.2).** `authenticate_request() -> AuthenticatedUser` in `engine/app/auth/services.py`, which the
decorators call, checks the `Authorization: Bearer` token (signature, expiry, type `access`), the Redis blacklist and
that the user still exists, and reads the role from the database. A Redis or database outage answers `503` (fail closed).
Other modules must protect endpoints only with `@login_required` / `@role_required` from `app.auth.decorators`, never
with Flask-JWT-Extended's own `@jwt_required`, which skips the blacklist and the database role check.
Other modules can still test their endpoints without logging in by patching it:

```python
monkeypatch.setattr("app.auth.decorators.authenticate_request", lambda: AuthenticatedUser(id=7, role="author"))
```

The patch target and the signature will not change when the real implementation arrives.

### `verify_socket_token` — `engine/app/auth/services.py`

```python
def verify_socket_token(token: str | None) -> AuthenticatedUser | None:
    """Same checks as ``login_required``, for the Socket.IO handshake (``websocket-events.md`` §3).

    Returns:
        The user, or ``None`` for a missing, malformed, expired or blacklisted token or a deleted user.

    Raises:
        ServiceUnavailable: Redis or the database is down; C3 then refuses the connection (fail closed).

    Idempotency: read-only.
    """
```

**Implemented (T-1.2):** same checks as `authenticate_request`; returns `None` for every refused token. When Redis or
the database is down it raises `ServiceUnavailable` (the caller refuses the connection too).

### `upload_image` / `delete_image` — `engine/app/uploads/services.py`

```python
def upload_image(file: FileStorage, *, owner_id: int | None = None) -> str:
    """Validate and store one image in the database (decision O3) and return its public URL.

    Args:
        file: the uploaded file from ``request.files``.
        owner_id: uploader; defaults to ``get_current_user().id``. Needed only outside a request (seed script).

    Returns:
        ``/api/images/{id}``. Store this string in your own table (``VARCHAR(512)``).

    Raises:
        PayloadTooLarge (413): over 5 MB.
        UnsupportedMediaType (415): the bytes are not JPEG, PNG or WebP (detected by content, not by file name or header).
        ValidationFailed (422): empty file.
        OwnerNotFoundError (``app.uploads.storage``): ``owner_id`` is not a committed user (a bug of the caller).
        The type check reads the file signature (magic bytes); the image is not decoded.

    Idempotency: not idempotent; every call stores a new image. The image is saved in its own short session and is
    committed at once, so it never commits or rolls back your unfinished changes; if your own save fails afterwards the
    image stays as an orphan, so call ``delete_image`` in that case. ``owner_id`` must already be committed (foreign key).
    ``file`` must not be ``None``: check ``request.files`` first (a missing field is your 422).
    """


def delete_image(url: str) -> None:
    """Delete the image behind a URL returned by ``upload_image``.

    Idempotent: an unknown id, an already deleted image, an empty string or any text that is not one of our image URLs is ignored.
    Pass only a URL your own table stored, never one a client sent (no ownership check).
    Call it after the row that showed the image was deleted or changed (and committed).
    """
```

**Implemented (T-1.4):** the bytes live behind the `ImageStorage` interface (`app/uploads/storage.py`); the default is
`DatabaseImageStorage` (table `images`, decision O3). `get_image(image_id)` and `get_image_content_type(image_id)`
serve the read route; all three functions take an optional keyword `storage=` (a fake in unit tests). In your tests use
a real database (`users_db` fixture) or patch `upload_image` where you import it.

- `owner_id` must be a **committed** user: the insert runs in its own short transaction (so it never commits your
  unfinished changes). Otherwise it raises `app.uploads.storage.OwnerNotFoundError` (a `ValueError`; a bug of the caller,
  not of the client).
- Do not call `upload_image` while holding a row lock (`SELECT ... FOR UPDATE`) on the owner: the insert waits at most
  3 s for it and then fails. It takes a second database connection for that moment (size the pool for it).
- Call `delete_image` only with a URL **your own table stored**, never with one that came from a client: there is no
  ownership check. Text that is not an image URL (empty string, other host, leading zeros) is ignored.

### `enqueue_comment_email` — `engine/app/email/services.py`

```python
def enqueue_comment_email(comment_id: int) -> None:
    """Queue the email to the trail author about a new comment (REQ-53). C2 calls it after the comment is committed.

    The job (``send_comment_email``) loads the comment itself; it sends nothing when the commenter is the trail author
    (decision K1). Retries: 3 times at 10, 30 and 60 seconds (``conventions.md`` §6). The job is idempotent per comment id.

    Returns:
        None. If the queue (Redis) is unreachable the error is logged and swallowed: a failed email never fails or
        rolls back the already saved comment.

    Raises:
        ValueError: ``comment_id`` is not a positive integer.
    """
```

**Implemented (T-2.3):** validates the id, then queues `app.email.jobs.send_comment_email(comment_id)` (by import path,
with the id only) with `Retry(max=3, interval=[10, 30, 60])`. It needs a Flask app context. While `SMTP_HOST` is empty
the email is switched off: nothing is queued and an INFO line is logged. Redis errors are logged (error type only) and
swallowed.

The job reads, read-only: `comments.id`, `user_id`, `trail_id`, `title`, `text`; `trails.name`, `author_id`; and
`users.first_name`, `last_name`, `email` of the trail author and of the commenter (all documented in `db-schema.md`).
It sends one plain-text email in Serbian to the trail author, who learns who commented, on which trail, and the text.
It sends nothing when the commenter is the trail author (decision K1) or the comment no longer exists. It closes its
database session before it talks to the SMTP server, so no connection is held while the server answers.

Delivery failures are raised, so RQ retries them (10, 30, 60 s). A permanent refusal (an SMTP 5xx answer, or a 5xx
refusal of every recipient) is logged by id and dropped, because a retry cannot help; a temporary one (421, 450, 451,
452) is retried. A delivered email is marked with `email:sent:comment:{id}` (`redis-keys.md`), so a retry or a job queued
twice usually sends once. This is best effort, not exactly-once: a crash between the send and the marker, a Redis outage
at that moment (logged, not raised, because raising would send the mail again), or two workers running the same id at
the same time can still send a second copy. Logs carry ids only, never addresses or text.

C2 calls it after the comment is committed (T-2.6); until then nothing in the code base queues this job.

### `enqueue_role_decision_email` — `engine/app/email/services.py` (C1 internal)

```python
def enqueue_role_decision_email(request_id: int) -> None:
    """Queue the email telling the requester the admin's decision on an author request (REQ-18).

    C1's ``users`` module calls it after the decision is committed; the HTTP answer never waits for the email. The job
    (``send_role_decision_email``, T-2.3) loads the request itself. Same retries and error handling as
    ``enqueue_comment_email``.

    Raises:
        ValueError: ``request_id`` is not a positive integer.
    """
```

**Implemented (T-2.3):** same queueing, switch-off and error handling as `enqueue_comment_email`; the job is
`app.email.jobs.send_role_decision_email(request_id)`. It reads `role_requests.status`, `rejection_reason` and the
requester's `first_name`, `email`, then sends the requester one email: "approved", or "rejected" with the admin's reason
(REQ-18). It sends nothing while the request is still pending or if it is gone. Idempotent per request id through
`email:sent:role-decision:{id}`; retries and permanent refusals as for the comment job.

### Answers to C3's "expected" rows (C1 confirms)

| Row | Answer |
|---|---|
| `verify_socket_token` | Confirmed; the parameter is `str \| None` (wider than `str`). |
| `upload_image` | Confirmed, returns the URL. Extra keyword-only `owner_id` (default: current user). Raises 413 / 415 / 422. |
| `delete_image` | Confirmed, idempotent. |
| `@login_required`, `@role_required` | Confirmed. `role_required` takes several roles; roles do not imply each other. `get_current_user()` as assumed. |
| `db-schema.md` OPEN on `image_url` | Closed: `image_url` stays a URL (see C1 `images`). C3 may remove the note. |
| `websocket-events.md` §5.2 OPEN on a bell entry | Closed: email and WebSocket event only. C3 may remove the note. |

### `seed` — `engine/app/users/seed.py`

```python
def seed(env: Mapping[str, str] | None = None) -> None: ...
class SeedConfigError(RuntimeError): ...
```

Creates one `admin`, one `author` and one `hiker` demo account (REQ-76) for the emails and passwords in the environment:
`SEED_ADMIN_EMAIL`, `SEED_ADMIN_PASSWORD`, `SEED_AUTHOR_EMAIL`, `SEED_AUTHOR_PASSWORD`, `SEED_HIKER_EMAIL`,
`SEED_HIKER_PASSWORD` (no defaults in code). Running it again changes nothing: an existing email is skipped and its
password is never overwritten. A missing or blank variable raises `SeedConfigError` listing all of them, and nothing is
created. Needs a Flask app context. C4's `scripts/seed.py` calls `app.users.seed.seed()` first (other modules'
seeds reference users); the six variables belong in `.env.example` (C4).

### What C1 calls from others

| Owner | Function | When |
|---|---|---|
| C3 | `emit_to_admins("role_request.created", ...)` | after an author request is committed |
| C3 | `emit_to_user(id, "role_request.reviewed", ...)`, `emit_to_admins(...)` | after approve / reject is committed |
| C3 | `disconnect_user(user_id)` (`websocket-events.md` §4) | after an account is deleted |
| C2 | `invalidate_trail_caches()` | after an account is deleted (cascade bypasses C2's services, REQ-60) |
| C4 | `get_redis()`, `get_queue()` | blacklist and lockout keys; email jobs |

Decision: a role request decision sends the email (REQ-18) and the WebSocket event only. No `notifications` entry is
created (the spec asks for no bell entry); C3's OPEN in `websocket-events.md` §5.2 is closed this way.

### React — `client/src/features/auth/`

```ts
// tokenStorage.ts: the only place that touches localStorage for the token (decision P9).
export function getToken(): string | null;
export function setToken(token: string): void;
export function clearToken(): void;

// AuthProvider.tsx / useAuth.ts: mounted in app/providers.tsx.
export interface AuthContextValue {
  user: User | null;          // from GET /api/auth/me; null when logged out
  isLoading: boolean;         // true while the stored token is being checked at start
  login(email: string, password: string): Promise<void>;
  logout(): Promise<void>;    // POST /api/auth/logout, then clearToken()
  refreshUser(): Promise<void>; // call after role_request.reviewed
}
export function useAuth(): AuthContextValue;

// ProtectedRoute.tsx: logged-in users only, otherwise redirect to /login. RoleRoute.tsx: also checks user.role.
export function ProtectedRoute(): JSX.Element;
export function RoleRoute(props: { roles: Role[] }): JSX.Element;
```

`User` and `Role` types match the user object in `api/auth.md`. **Real since T-1.3:** `AuthProvider` checks the stored
token with `GET /api/auth/me` at start. `useAuth`, `ProtectedRoute` (redirects to `/login` and remembers the page in
`location.state.from`) and `RoleRoute` (shows an access-denied message for a wrong role) are implemented. `logout()`
always clears the local session, even when the request fails. `useAuth` outside an `AuthProvider` returns the logged-out
value (`user: null`, `isLoading: false`, functions that reject) and never throws. The user menu (login and register
links, or the name and "Odjava") is contributed through the `navigation` export of `features/auth/routes.tsx`, order 1000.


## C2 Kiki

Package paths are under `engine/app/`. Same rules as the other sections: synchronous functions, plain data in and out
(no ORM objects). They need the Flask app context.

### Shared types

```python
# engine/app/trails/types.py
class Difficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


# engine/app/social/types.py
@dataclass(frozen=True, slots=True)
class TopAuthor:
    author_id: int
    first_name: str
    last_name: str
    avg_rating: float        # average of all ratings over all of the author's trails, 2 decimals
    rating_count: int        # always >= 1


@dataclass(frozen=True, slots=True)
class TrailSummary:
    id: int
    name: str
    difficulty: Difficulty
    avg_rating: float | None  # None when the trail has no ratings


@dataclass(frozen=True, slots=True)
class AuthorStats:
    trail_count: int
    avg_rating: float | None  # None when the author has no ratings (decision O2)
    rating_count: int
    trails: list[TrailSummary]
```

### `get_top_authors` — `engine/app/social/services.py`

```python
def get_top_authors(limit: int) -> list[TopAuthor]:
    """Return the best rated authors (REQ-56, REQ-58).

    Args:
        limit: how many authors, 1 – 50.

    Returns:
        At most ``limit`` authors ordered by average rating, then number of ratings (both descending), then author id
        (decision O2). Authors without ratings are left out; empty list when nobody was rated. Cached in
        ``cache:authors:top``.

    Raises:
        ValueError: ``limit`` out of range.
        sqlalchemy.exc.OperationalError: database unavailable. A Redis error is logged and the database is used.

    Idempotency: read-only (read-through cache).
    """
```

**Stub:** checks `limit`, returns `[]` and logs at DEBUG.

### `get_author_stats` — `engine/app/social/services.py`

```python
def get_author_stats(author_id: int) -> AuthorStats | None:
    """Statistics for the author profile page (REQ-54).

    Returns:
        ``None`` when the user does not exist or does not have the role ``author``. ``trails`` holds all trails of the
        author, newest first (not paginated). Not cached.

    Raises:
        sqlalchemy.exc.OperationalError: database unavailable.

    Idempotency: read-only.
    """
```

**Stub:** returns `None` and logs at DEBUG.

### `invalidate_trail_caches` — `engine/app/social/services.py`

```python
def invalidate_trail_caches() -> None:
    """Delete ``cache:trails:popular`` and ``cache:authors:top`` (REQ-60).

    C2 calls it after every change of a trail, rating or favorite. C1 calls it after deleting a user (REQ-16), because
    the database cascade removes trails, ratings and favorites without passing through C2's services (decision W5).

    Raises:
        Nothing. A Redis error is logged; the entries then expire by TTL.

    Idempotency: yes (deleting a missing key is a no-op).
    """
```

**Stub:** logs `INFO social stub: invalidate trail caches` and returns.

### Answers to "Functions C3 expects" (C2 rows)

`get_top_authors` and `get_author_stats` are **confirmed** with the signatures above. `get_author_stats` does not
paginate. The trail and massif columns C3 listed are **confirmed** (`db-schema.md`).

### Functions C2 expects from other members (expected, owner confirms)

| Owner | Function | Assumed signature | C2 uses it for |
|---|---|---|---|
| C1 | `@login_required`, `@role_required(role)`, `get_current_user` | as in the C3 table | Every C2 endpoint |
| C1 | `upload_image`, `delete_image` | as in the C3 table | Trail image, comment image, log images of a deleted trail |
| C1 | `enqueue_comment_email` | `def enqueue_comment_email(comment_id: int) -> None` | Email to the trail author (REQ-53) |
| C1 | user columns (read-only) | `users.id`, `users.first_name`, `users.last_name`, `users.role` | Trail author, comments, top authors |
| C3 | `get_trail_log_image_urls` | `def get_trail_log_image_urls(trail_id: int) -> list[str]`, read-only, empty list when none | Read before a trail is deleted; C2 removes the images after the commit |
| C4 | `invalidate_weather_cache`, `get_redis` | section C4 (confirmed) | Coordinate change (REQ-62), caches |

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

**Implemented (T-1.8).** The web process sends through the app's Socket.IO server, other processes publish to the
Redis message queue. Callers need `REDIS_URL` (app config or environment), nothing else. With Redis unreachable a call
logs at ERROR level and returns after a few seconds (about 10 s at worst in the web process).

### `disconnect_user` — `engine/app/realtime/emit.py`

```python
def disconnect_user(user_id: int) -> None:
    """Close every open socket of one user. C1 calls it after an account is deleted (and the delete is committed).

    Works from any process. The client gets a server-side disconnect and does not reconnect by itself.

    Raises:
        ValueError: ``user_id`` is not a positive integer.
        Never raises for Redis / Socket.IO failures (logged at ERROR level; outside the web process the sockets then
        stay open).

    Idempotency: yes; a user with no open socket is a no-op.
    """
```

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

**Implemented (T-1.9).** Needs only an app context, so it works in a request, an RQ job and the storm worker. It
commits the current session: call it after your own changes are committed. On a database error the session is rolled
back and stays usable. The event carries the recipient's `unread_count`, and `occurred_at` equals the notification's
`created_at`. Announcing is best effort: if it fails after the commit, the error is logged and the call still succeeds,
and a repeated call does not send the event again.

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
        LookupError: the trail (or ``log_id`` when given) does not exist.
        sqlalchemy.exc.OperationalError: database unavailable.

    Idempotency: yes. All rows are written in one ``INSERT ... SELECT ... ON CONFLICT (user_id, event_key) DO NOTHING
    RETURNING`` statement, committed, then emitted only for the returned rows. A second call with the same ``event_key``
    writes and emits nothing.
    """
```

**Implemented (T-1.9).** Same transaction and announcing rules as `create_notification`. `LookupError` is also raised
for a `log_id` that does not exist (also on a repeated call after the log was deleted). The unread counts of all
recipients are read in one query and the events are sent one by one. When Redis is unreachable the remaining events are
skipped (also for recipients who are online), so the call is delayed by seconds, not by seconds per recipient; the
stored rows still show up in the list.

#### Event keys

| Type | `event_key` | Built by |
|---|---|---|
| `trail_log` | `trail_log:{log_id}` | C3 |
| `storm_alert` | `storm:{trail_id}:{event_type}:{YYYY-MM-DD}` — UTC date when the storm starts | C4 (same identity as the Redis dedupe key `storm:sent:{trail_id}:{event_type}:{date}`, decision W1) |

### `get_trail_log_image_urls` — `engine/app/activity/services.py`

```python
def get_trail_log_image_urls(trail_id: int) -> list[str]:
    """Image URLs of the trail's traversal logs, for the caller that is about to delete the trail.

    Returns:
        The URLs of the logs that have an image (never ``None``); an empty list when none has one, and also when the
        trail does not exist.

    Raises:
        sqlalchemy.exc.OperationalError: database unavailable.

    Idempotency: read-only. Read it BEFORE the trail is deleted: the database cascade removes the log rows without
    passing through any service.
    """
```

**Implemented (T-2.10).** The call in `delete_trail` (read the URLs, commit the delete, then `delete_image` each URL, a
failure only logged) is added by C2, not by C3.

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

**Implemented (T-2.11).** One query over `follows` joined with `trails`, grouped by trail and ordered by `trail_id`. Coordinates
are the stored `float` values, not rounded; `follower_count` is exact. The function lives in `app/activity/follows.py` and
is re-exported by `app.activity.services`, so `from app.activity.services import get_followed_trails` keeps working.
`notify_followers` is also called by C3 for every new traversal log (api/activity.md), so it is ready for C4's storm worker.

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
- `TrailLogs` joins `trail:{trailId}` with `useTrailRoom(trailId)` and refreshes on `trail.log.created` (hooks: next section).
- Exported from `client/src/features/activity/index.ts`.
- **Stub:** `TrailLogs` renders `<section data-testid="trail-logs">Traversal log coming soon</section>`;
  `FollowButton` renders a disabled `<button>Follow</button>`. Same props.

> OPEN: `JSX.Element` vs `React.ReactElement` return type follows whatever C2 sets in the React skeleton (T-0.6).

### React hooks — `client/src/realtime/` (real since T-1.8)

```ts
// index.ts: other modules import only from here ('../../realtime').
export { SocketProvider };  // mounted in app/providers.tsx inside AuthProvider; also renders the notification toasts

/** Listens for one server event (types: ServerEventMap, one payload per event of websocket-events.md §5). */
export function useSocketEvent<E extends ServerEventName>(
  event: E,
  handler: (payload: ServerEventMap[E]) => void,
): void;

/** Joins `trail:{id}` while mounted. Components that ask for the same trail share one subscription. */
export function useTrailRoom(trailId: number | null | undefined): void;

/** Runs after every (re)connect that happens while mounted: reload what is on screen. */
export function useOnSocketConnect(callback: () => void): void;
```

- All three are safe without a `SocketProvider` and while logged out: they do nothing, so isolated tests of other modules
  need no setup. To test event handling, call the handler passed to `useSocketEvent` through a mocked `realtime` module.
- `useSocketEvent` keeps the newest `handler` without re-subscribing, so an inline arrow function is fine.
- `useTrailRoom` is the only way to send `trail.subscribe`. The trail page (C2) or `TrailLogs` (C3) calls it; `WeatherWidget`
  (C4) may call it too (`useTrailRoom(trailId)`): the room is left only when the last of them unmounts.
- Events are at most once. Always load data over REST first and use events only to refresh it; add `useOnSocketConnect`
  with the same reload function.
- Types for every payload (`NotificationCreatedPayload`, `StormAlertPayload`, `TrailLogCreatedPayload`, …) are exported
  from `realtime`. The bell (T-1.9) uses `useSocketEvent('notification.created', …)` for the counter; the toast is already
  shown by the provider and must not be added again.

### React — `client/src/features/notifications/` (real since T-1.9)

- `routes.tsx` exports the protected page `/notifications` and the header bell (`navigation`, order 800: after "Staze" (10),
  before "Moj profil" (900) and the user menu (1000)). Both are for logged-in users only.
- The unread count has one client-side source of truth (`unreadStore.ts`, shared by the bell and the page). It always holds a
  number from the server (list `meta.unread_count`, `GET /api/notifications/unread-count`, the PATCH answers or the
  `notification.created` event), never +1/-1. It is `null` ("unknown", no badge) before the first load and after a failed load.
  Older answers never overwrite newer ones, and logout or another account empties it.
- The initial load is plain REST, so the bell works without a WebSocket. Other modules need nothing from this module: a new
  notification only needs `create_notification` / `notify_followers` on the server. The toast comes from the `SocketProvider`.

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

> RESOLVED (C4, T-0.10): C3 exposes `purge_expired_reports() -> int` and C4's storm worker calls it once per cycle,
> independent of the weather API (section C4, "Storm worker").

## C4 Vuk

Package paths are under `engine/app/`. Same rules as the other sections: synchronous functions, safe to call from the web
process, the RQ worker and the storm worker, plain data in and out (no ORM objects).

### Shared types

```python
# engine/app/weather/types.py
from enum import StrEnum
from typing import TypedDict


class WeatherStatus(StrEnum):
    OK = "ok"                    # fresh data (cache younger than WEATHER_FRESH_TTL_S, or a successful API call)
    STALE = "stale"              # API unavailable, backup copy returned ("podaci možda nisu aktuelni", REQ-42)
    UNAVAILABLE = "unavailable"  # API unavailable and no backup ("prognoza trenutno nije dostupna", REQ-42)


class CurrentConditions(TypedDict):
    temperature_c: float
    wind_speed_kmh: float
    precipitation_mm: float
    visibility_m: float | None   # None when the model gives no visibility for that point
    weather_code: int            # WMO code (Open-Meteo `weather_code`)


class DailyForecast(TypedDict):
    date: str                    # ISO date, Europe/Belgrade calendar day
    temperature_max_c: float
    temperature_min_c: float
    precipitation_sum_mm: float
    wind_speed_max_kmh: float
    weather_code: int


class WeatherResult(TypedDict):
    status: WeatherStatus
    current: CurrentConditions | None   # None only when status is UNAVAILABLE
    daily: list[DailyForecast]          # exactly 3 items (the next three days, REQ-35), [] when UNAVAILABLE
    fetched_at: str | None              # ISO 8601 UTC time of the API call the data came from


class StormEventType(StrEnum):
    THUNDERSTORM = "thunderstorm"
    STRONG_WIND = "strong_wind"
    HEAVY_PRECIPITATION = "heavy_precipitation"
```

### `get_redis` — `engine/app/infra/redis.py`

```python
def get_redis() -> redis.Redis:
    """Return the process-wide Redis client for ``REDIS_URL`` (one connection pool per process, created lazily).

    The client uses ``decode_responses=True`` (values are ``str``). Every caller uses this function; nobody creates
    their own client (conventions §7).

    Raises:
        Nothing on creation (no connection is opened). ``redis.exceptions.ConnectionError`` / ``TimeoutError`` are raised
        by the first command when Redis is down; callers map that to ``503 SERVICE_UNAVAILABLE`` (conventions §3) or,
        in workers, skip / retry the job.
    """
```

### `get_queue` — `engine/app/infra/queue.py`

```python
def get_queue(name: str = "default") -> rq.Queue:
    """Return the RQ queue ``name`` bound to ``REDIS_URL``.

    RQ stores pickled bytes, so the queue uses its own connection with ``decode_responses=False``; never pass
    ``get_redis()`` to RQ. Allowed names: ``"default"`` (the only queue the worker container listens to). Job timeout and
    retry are set by the caller per job (conventions §6: 60 s default, PDF 180 s, email ``Retry(max=3, interval=[10, 30, 60])``).

    Raises:
        ValueError: unknown queue name.
        redis.exceptions.ConnectionError: raised by ``enqueue`` when Redis is down (callers map it to 503).
    """
```

**Stub:** none needed; both functions are delivered in the Iteration 0 engine skeleton.

### `get_weather` — `engine/app/weather/services.py`

```python
def get_weather(lat: float, lon: float) -> WeatherResult:
    """Current conditions and a 3-day forecast for a peak (REQ-35 – REQ-44).

    Flow: coordinates are rounded to 2 decimals (trails with the same peak share one cache entry, REQ-38) →
    fresh cache ``weather:current:{lat}:{lon}`` → on miss, Open-Meteo through the shared circuit breaker
    (timeout ``WEATHER_TIMEOUT_S``) → on success write the fresh entry (TTL ``WEATHER_FRESH_TTL_S``) and the backup
    ``weather:stale:{lat}:{lon}`` (TTL ``WEATHER_STALE_TTL_S``) → on failure or open breaker return the backup with
    status ``STALE``, or ``UNAVAILABLE`` when there is no backup.

    Args:
        lat: latitude in [-90, 90]; lon: longitude in [-180, 180] (as stored on the trail, not rounded).

    Returns:
        A ``WeatherResult``. Never raises because of the weather API or Redis (REQ-44): a Redis error is logged and
        gives ``UNAVAILABLE`` (the API is not called without the breaker).

    Raises:
        ValueError: coordinates out of range (a programming error; trail coordinates are validated on input).

    Idempotency: yes (read-through cache).
    """
```

**Stub (in the code since T-0.10, real in T-1.10):** returns `{"status": "unavailable", "current": None, "daily": [], "fetched_at": None}` and logs at DEBUG.

### `invalidate_weather_cache` — `engine/app/weather/services.py`

```python
def invalidate_weather_cache(lat: float, lon: float) -> None:
    """Delete the fresh and the backup weather entries for a peak (the only manual invalidation, REQ-62).

    Called by C2 after a trail's peak coordinates change, once for the old and once for the new location.
    Coordinates are rounded the same way as in ``get_weather``.

    Raises:
        Nothing. A Redis error is logged; the entries then expire by TTL.

    Idempotency: yes (deleting a missing key is a no-op).
    """
```

**Stub (in the code since T-0.10, real in T-1.10):** logs `INFO weather stub: invalidate lat=<lat> lon=<lon>` and returns.

### Circuit breaker (internal, documented because the web process and the storm worker share it)

State lives in Redis (REQ-43), keys in `redis-keys.md`:

- **closed** — no `weather:breaker:open` and no `weather:breaker:tripped`. Every API error or timeout increments
  `weather:breaker:failures`; a success deletes it. At `BREAKER_FAILURE_THRESHOLD` (5) consecutive failures the breaker opens.
- **open** — `weather:breaker:open` exists (TTL `BREAKER_OPEN_S`, 60 s) and `weather:breaker:tripped` is set. No API calls.
- **half-open** — `open` has expired but `tripped` still exists. Exactly one process wins `SET weather:breaker:probe NX`
  and makes the probe call; everybody else behaves as open. Probe success → delete `tripped`, `failures`, `probe` (closed).
  Probe failure → set `open` again (open).

### Storm worker (C4) — how it uses other modules

One cycle every `STORM_INTERVAL_MIN` (30) minutes, guarded by `storm:scheduler:lock` so only one storm worker runs a cycle:

1. `purge_expired_reports()` (C3). Runs every cycle, independent of the weather API; an exception is logged and the cycle
   continues. (Resolves the C3 OPEN on who deletes expired reports.)
2. `get_followed_trails()` (C3); group the trails by rounded peak coordinates (one API call per group).
3. Per group: fresh cache, else the API through the breaker. Never the stale backup (decision K2). API unavailable →
   that group is skipped this cycle (REQ-49).
4. Detect events in the next 24 hours from the hourly forecast:

   | `event_type` | Condition (any hour in the next 24 h) | Config |
   |---|---|---|
   | `thunderstorm` | WMO `weather_code` 95 – 99 | – |
   | `strong_wind` | `wind_speed_10m` > threshold | `STORM_WIND_KMH`, default 60 (spec example, REQ-47) |
   | `heavy_precipitation` | `precipitation` (per hour) ≥ threshold | `STORM_PRECIP_MM_H`, default 10 |

   `starts_at` = first matching hour, `ends_at` = last hour of that consecutive run (both ISO 8601 UTC, always present).
5. Per trail and event: `SET storm:sent:{trail_id}:{event_type}:{date} NX` (date = UTC date of `starts_at`, decision W1).
   If the key was set:
   - `notify_followers(trail_id, NotificationType.STORM_ALERT, message, event_key, payload=...)` (C3) with
     `event_key = storm:{trail_id}:{event_type}:{date}` and
     `payload = {"trail_name", "event_type", "starts_at", "ends_at"}`;
     `message` in Serbian, e.g. `Upozorenje: grmljavina na stazi „Midžor“ od 11.12. u 15:00.` (local time Europe/Belgrade);
   - then `emit_to_trail(trail_id, "storm.alert", payload | {"trail_id"})` (C3, `websocket-events.md` §5.5).
   - If `notify_followers` raises, the dedupe key is deleted so the next cycle retries (the notification `event_key`
     prevents duplicates anyway).

> OPEN: `STORM_PRECIP_MM_H = 10` is not in the spec (it only says "obilne padavine"). It goes into `docs/decisions.md`
> after PR #1 (T-0.1) is merged. Team confirms.

### Configuration — `engine/app/config.py`

Every value comes from an environment variable (conventions §8). Secrets and addresses have no default in code.
`load_settings` checks every value at start and the app refuses to start with a missing or invalid one. The SMTP
variables belong to C1's email module (T-2.3); the JWT variables below are read by the skeleton (T-0.3) because
Flask-JWT-Extended needs them.

| Variable | Default | Used by |
|---|---|---|
| `DATABASE_URL` | – (required) | all |
| `REDIS_URL` | – (required) | `get_redis`, `get_queue`, Socket.IO message queue (C3) |
| `CORS_ORIGINS` | – (required, client URL only, REQ-67) | Flask-CORS, Socket.IO |
| `JWT_SECRET_KEY` | – (required, at least 32 characters) | Flask-JWT-Extended (C1) |
| `JWT_ACCESS_TOKEN_EXPIRES` | `3600` (seconds) | Flask-JWT-Extended (C1) |
| `WEATHER_API_URL` | `https://api.open-meteo.com/v1/forecast` | weather |
| `WEATHER_TIMEOUT_S` | `5` | weather |
| `WEATHER_FRESH_TTL_S` | `1800` (30 min, REQ-38) | weather |
| `WEATHER_STALE_TTL_S` | `21600` (6 h, REQ-39) | weather |
| `BREAKER_FAILURE_THRESHOLD` | `5` | weather |
| `BREAKER_OPEN_S` | `60` | weather |
| `STORM_INTERVAL_MIN` | `30` | storm worker |
| `STORM_WIND_KMH` | `60` | storm worker |
| `STORM_PRECIP_MM_H` | `10` | storm worker |
| `REPORT_TTL_HOURS` | `24` | reports (C3) |
| `PDF_FONT_DIR` | `engine/app/reports/fonts` (bundled by C3) | reports (C3): directory with `DejaVuSans.ttf` and `DejaVuSans-Bold.ttf` |
| `SOCKETIO_ASYNC_MODE` | `gevent` (`threading` for local runs and tests) | Socket.IO |
| `SMTP_HOST` | empty = email switched off (nothing is queued or sent) | email (C1) |
| `SMTP_PORT` | `587` (1 to 65535; only read when `SMTP_HOST` is set) | email (C1) |
| `SMTP_SECURITY` | `starttls` (`starttls`, `ssl` or `none`) | email (C1) |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | empty = no login; set both or neither, ASCII only, and not with `SMTP_SECURITY=none` (it would send the login unencrypted). The password is not in `repr(Settings)` and not in `to_flask_config()` | email (C1) |
| `SMTP_FROM` | – (required when `SMTP_HOST` is set; a bare address, no display name) | email (C1) |
| `SMTP_TIMEOUT_S` | `10` (at most 30). Per socket operation (connect, each answer), not for the whole send; the job is cut off after 60 s | email (C1) |
| `LOG_LEVEL` | `INFO` | logging |

`PDF_FONT_DIR` replaces the earlier `PDF_FONT_PATH`: the report needs a regular and a bold font, and C3 bundles both
with their license in `reports/fonts/`, so no system font is installed in the image.

### Client runtime config — `client/public/config.js`

```ts
// Read by C2's API client and C3's SocketContext. Defined in client/src/app (C2) as:
interface RuntimeConfig {
  API_URL: string;     // e.g. "http://192.168.1.10:5000/api"
  SOCKET_URL: string;  // e.g. "http://192.168.1.10:5000" (Socket.IO path stays /socket.io)
}
declare global {
  interface Window { __CONFIG__: RuntimeConfig }
}
```

- `client/public/config.js` in the repo holds `localhost` values for `npm run dev`.
- In Docker the client container writes `config.js` at start from `CLIENT_API_URL` and `CLIENT_SOCKET_URL`, so another
  computer only needs a different `.env`, no rebuild (multi-machine, REQ-79). Loaded by `index.html` before the bundle.
- (Resolves the C3 OPEN on the socket URL key: `SOCKET_URL`.)

### React component — `client/src/features/weather/`

```tsx
// WeatherWidget.tsx — current conditions and the 3-day forecast for a trail's peak (REQ-35, REQ-42, REQ-44).
export interface WeatherWidgetProps {
  trailId: number;
}
export function WeatherWidget({ trailId }: WeatherWidgetProps): JSX.Element;
```

- Fetches `GET /api/trails/{trailId}/weather` (`api/weather.md`) through the shared Axios instance (C2).
- Shows "Podaci možda nisu aktuelni" for `stale` and "Prognoza trenutno nije dostupna" for `unavailable` or a request
  error. Never throws to the trail page (REQ-44): its own error state and error boundary.
- Listens for `storm.alert` through `SocketContext` (C3) for the room the trail page already joined, shows the alert
  and refetches. It does not send `trail.subscribe` itself.
- Exported from `client/src/features/weather/index.ts`.
- **Stub:** renders `<section data-testid="weather-widget">Weather coming soon</section>`. Same props.

### Answers to "Functions C3 expects" (C4 rows)

`get_redis`, `get_queue` and the config keys `REDIS_URL` and `REPORT_TTL_HOURS` (default 24) are **confirmed** as
assumed by C3, with the details above (separate RQ connection). The font setting is `PDF_FONT_DIR` (a directory,
default the bundled `reports/fonts`) instead of `PDF_FONT_PATH`.
