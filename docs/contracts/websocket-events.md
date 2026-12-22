# WebSocket events

> **Status: DRAFT (T-0.9).** Owner: C3 Nikola. Every member who emits or consumes an event approves changes (CLAUDE.md §5).
> Covers REQ-04, REQ-05, REQ-19, REQ-34, REQ-46, REQ-48, REQ-68. Field names `snake_case`, timestamps ISO 8601 UTC (conventions §1).

## 1. Transport

- Library: Flask-SocketIO on the Engine, `socket.io-client` in the browser (decisions: tech stack).
- **Transport: WebSocket only.** The client connects with `transports: ["websocket"]`; the server does not rely on
  HTTP long-polling. (Spec REQ-04 asks for WebSocket; one Gunicorn worker means no sticky-session problem either way.)
- Server: Gunicorn, one worker, gevent with `gevent-websocket`
  (`gunicorn -k geventwebsocket.gunicorn.workers.GeventWebSocketWorker -w 1 wsgi:app`).
  Source: https://flask-socketio.readthedocs.io/en/latest/deployment.html ("Gunicorn Web Server"). Verified in spike
  `spikes/c3/socketio-mq/`. Exact command and pinned versions are owned by C4 (engine root files).
- Namespace: default `/` only.
- URL: `window.__CONFIG__` socket URL (decision P9, owned by C4). Path: Socket.IO default `/socket.io`.

> RESOLVED (C4, T-0.10): the key is `window.__CONFIG__.SOCKET_URL` (`module-interfaces.md`, section C4).

## 2. Redis message queue

- Flask-SocketIO is created with `message_queue=<REDIS_URL>` and `channel="socketio"` (conventions §7 prefix table).
- Any process that is not the web server (RQ worker, storm worker) emits through a queue-only instance:
  `SocketIO(message_queue=REDIS_URL, channel="socketio")` (no Flask app passed). C3's `emit_*` helpers pick the right
  instance, so callers never create one themselves (`module-interfaces.md`, section C3).
- The web server process applies `gevent.monkey.patch_all()` at the top of `wsgi.py`, before every other import
  (Flask-SocketIO docs, "Emitting from an External Process"). RQ and storm worker processes are not monkey-patched.
- Delivery is **at most once** (Redis pub/sub): a client that is offline at emit time does not get the event.
  The durable source of truth is the `notifications` table (REQ-48). Events are UI signals only.
- Emit only **after** the database transaction that produced the data has committed.

## 3. Handshake (authentication)

1. Client connects with the access token in the Socket.IO `auth` payload: `io(url, { transports: ["websocket"], auth: { token } })`.
   The token is never sent in the query string (query strings end up in access logs).
2. Server `connect` handler calls `verify_socket_token(token)` (C1, `module-interfaces.md`). It performs the same checks as
   `@login_required`: signature, expiry, blacklist (`auth:blacklist:{jti}`), user exists; role is read from the database.
3. Result:
   - valid → connection accepted; server joins the socket to `user:{id}` and, if role is `admin`, to `admins`.
   - missing / invalid / expired / **blacklisted** token, or deleted user → connection refused. The client receives
     `connect_error` with `data = { "code": "UNAUTHORIZED", "message": "Authentication required." }` and must not retry
     with the same token.
   - Redis unavailable while checking the blacklist → refused the same way (fail-closed; detail only in server log).
4. The client never chooses `user:{id}` or `admins`; the server assigns them. No client event can join them.

> RESOLVED (T-1.8): an accepted connection is not closed when its token is later blacklisted or expires. On logout the
> client disconnects its own socket. The server keeps the token in memory per socket, checks it again on every
> `trail.subscribe` (ack `UNAUTHORIZED` if it is no longer valid) and forgets it on disconnect. Sockets are not revoked
> on logout from another device.

## 4. Rooms

| Room | Who is in it | How a socket joins | Authorization (server side) |
|---|---|---|---|
| `user:{id}` | All sockets of user `{id}` (several tabs allowed) | Automatically on connect | Only the user whose token was verified |
| `admins` | All sockets of users whose role (from DB) is `admin` | Automatically on connect | Role read from DB at connect |
| `trail:{id}` | Sockets that currently have trail `{id}`'s detail page open | Client event `trail.subscribe` | Valid connection, trail exists |

Client → server events (the only ones the client may send):

| Event | Payload | Ack (callback) |
|---|---|---|
| `trail.subscribe` | `{ "trail_id": 42 }` | `{ "ok": true }` or `{ "ok": false, "error": { "code": "NOT_FOUND" \| "VALIDATION_ERROR" \| "UNAUTHORIZED" \| "SERVICE_UNAVAILABLE", "message": "..." } }` |
| `trail.unsubscribe` | `{ "trail_id": 42 }` | `{ "ok": true }` |

- `trail_id` must be a positive integer; anything else → `VALIDATION_ERROR`.
- A socket may be in at most 20 `trail:*` rooms; more → `VALIDATION_ERROR` (protects the server from a client loop).
  Subscribing again to a trail the socket is already in takes no new place.
- `trail.unsubscribe` with an invalid `trail_id` also gets `VALIDATION_ERROR`; leaving a room twice is `{ "ok": true }`.
- The database or Redis being unreachable during `trail.subscribe` → `SERVICE_UNAVAILABLE`; the connection stays open
  and the client may retry later.
- Followers get their per-user notifications in `user:{id}`, whether or not the trail page is open (REQ-34).

> OPEN: `trail:{id}` is defined as "viewers of the trail page", not "followers". Followers are notified through
> `notification.created` in `user:{id}`. Plan rada said "soba pratilaca staze"; the viewer room also refreshes the log list
> for non-followers who have the page open (REQ-30). Team confirms.

> RESOLVED (T-1.8): a role change does not drop sockets: C1 calls `emit_to_user(user_id, "role_request.reviewed", ...)`
> and the client refreshes `/auth/me`. After deleting an account C1 calls `disconnect_user(user_id)`
> (`module-interfaces.md`, section C3).

## 5. Server → client events

All payloads are JSON objects. Every event has `occurred_at` (UTC). Only `notification.created` triggers a toast and the
bell counter; every other event only refreshes data already on screen.

### 5.1 `role_request.created` (REQ-19)

- Room: `admins`. Emitted by: C1 (`users` module) via `emit_to_admins`, after the author request is committed.
- Toast: **no** (admin request list refreshes live).

```json
{
  "request_id": 17,
  "user": { "id": 5, "first_name": "Marko", "last_name": "Marković", "email": "marko@example.com" },
  "status": "pending",
  "created_at": "2026-12-10T09:15:00Z",
  "occurred_at": "2026-12-10T09:15:00Z"
}
```

### 5.2 `role_request.reviewed` (REQ-17, REQ-19)

- Rooms: `user:{requester_id}` (the requester) **and** `admins` (other admins' lists drop the request).
  Emitted by: C1 via `emit_to_user` and `emit_to_admins`, after the decision is committed.
- Toast: **no** by itself.

```json
{
  "request_id": 17,
  "user_id": 5,
  "status": "rejected",
  "rejection_reason": "Profile is incomplete.",
  "reviewed_by": 1,
  "reviewed_at": "2026-12-10T10:02:00Z",
  "occurred_at": "2026-12-10T10:02:00Z"
}
```

`rejection_reason` is `null` when `status` is `approved`.

> RESOLVED (C1, T-0.7): no toast and no bell entry. A decision sends the email (REQ-18) and this WebSocket event only.

### 5.3 `trail.log.created` (REQ-30, REQ-34)

- Room: `trail:{trail_id}`. Emitted by: C3 (`activity` service) via `emit_to_trail`, after the log is committed.
- Toast: **no** (refreshes the log list and the record on an open trail page).

```json
{
  "trail_id": 42,
  "log": {
    "id": 311,
    "user": { "id": 8, "first_name": "Ana", "last_name": "Jović" },
    "traversed_on": "2026-12-09",
    "duration_min": 245,
    "distance_km": 14.2,
    "weather_condition": "snow",
    "image_url": null,
    "created_at": "2026-12-10T11:00:00Z"
  },
  "is_new_record": true,
  "occurred_at": "2026-12-10T11:00:00Z"
}
```

Edits and deletes of a log do not emit an event in this version; the page refreshes on next load.

> OPEN: add `trail.log.updated` / `trail.log.deleted` later if the team wants a live record after edits.

### 5.4 `notification.created` (REQ-34, REQ-46, REQ-48)

- Room: `user:{user_id}` of every recipient. Emitted by: C3 (`notifications` service, inside `create_notification` and
  `notify_followers`) after the row is committed. Called by C3 (new log) and C4 (storm worker).
- **Toast: yes.** The only event that shows a toast and increments the bell counter. One notification = one toast.
- Not emitted when the insert was skipped because `(user_id, event_key)` already existed (idempotent repeat).

```json
{
  "notification": {
    "id": 9021,
    "type": "storm_alert",
    "trail_id": 42,
    "log_id": null,
    "message": "Storm warning for \"Stara planina – uspon na Midžor\": thunderstorm expected.",
    "payload": { "trail_name": "Stara planina – uspon na Midžor", "event_type": "thunderstorm", "starts_at": "2026-12-11T14:00:00Z" },
    "is_read": false,
    "read_at": null,
    "created_at": "2026-12-10T12:30:00Z"
  },
  "unread_count": 3,
  "occurred_at": "2026-12-10T12:30:00Z"
}
```

`notification` has the same shape as one item of `GET /api/notifications` (`api/notifications.md`).

### 5.5 `storm.alert` (REQ-46)

- Room: `trail:{trail_id}`. Emitted by: C4 (storm worker) via `emit_to_trail`, after `notify_followers` returned.
- Toast: **no** (refreshes the weather widget on an open trail page; followers already got `notification.created`).

```json
{
  "trail_id": 42,
  "trail_name": "Stara planina – uspon na Midžor",
  "event_type": "thunderstorm",
  "starts_at": "2026-12-11T14:00:00Z",
  "ends_at": "2026-12-11T18:00:00Z",
  "occurred_at": "2026-12-10T12:30:00Z"
}
```

> RESOLVED (C4, T-0.10): the three `event_type` values are confirmed; `starts_at` and `ends_at` are always present
> (detection rules in `module-interfaces.md`, section C4, "Storm worker").

## 6. Client behaviour (C3 `client/src/realtime/`)

- One connection per logged-in browser tab, opened after login, closed on logout and replaced when another user logs in
  (nothing of the previous account is delivered to the next). Not opened while logged out.
- The token is sent only in the `auth` payload, as a function that reads it at every (re)connect, so a reconnect uses the
  newest token. It is never put in the URL and never logged.
- Reconnect after a network error: Socket.IO default exponential backoff.
- `connect_error` with `UNAUTHORIZED` does **not** log the user out by itself, because the server also answers it when
  Redis or the database is down (§3). The client calls `refreshUser()` (`GET /api/auth/me`): a bad token gets 401 and the
  API client ends the session; if the server is down the user stays logged in. Socket.IO does not retry a refused
  handshake, so the client retries itself after 1 s, doubling up to 30 s, until it connects or the session ends.
- The same check runs after `disconnect` with reason `io server disconnect` (for example `disconnect_user`), which
  Socket.IO also does not retry, and after a `trail.subscribe` ack `UNAUTHORIZED`.
- Trail rooms: `trail.subscribe` is sent for the first component that needs a trail and `trail.unsubscribe` after the last
  one has left. After every reconnect all wanted rooms are subscribed again. Ack `SERVICE_UNAVAILABLE` is retried 3 times
  (2 s, 4 s, 6 s); `NOT_FOUND` and `VALIDATION_ERROR` are not retried; none of them breaks the page.
- Modules reload their data after every (re)connect (`useOnSocketConnect`): missed events are not replayed, and the screen
  must never depend on events alone.
- Toast: only `notification.created` creates a toast, one per notification (repeats of the same `notification.id` are
  ignored). `notification.message` is rendered as plain text. The toast is an `aria-live="polite"` region, can be closed,
  disappears after 6 s and at most 5 are shown at once (the durable list is the bell, REQ-48).

## 7. Event summary

| Event | Room(s) | Emitted by | Toast |
|---|---|---|---|
| `role_request.created` | `admins` | C1 | no |
| `role_request.reviewed` | `user:{id}`, `admins` | C1 | no |
| `trail.log.created` | `trail:{id}` | C3 | no |
| `notification.created` | `user:{id}` | C3 (called by C3, C4) | **yes** |
| `storm.alert` | `trail:{id}` | C4 | no |
