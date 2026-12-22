# Redis keys

> **Status: DRAFT (T-0.10).** C4 Vuk keeps this file; each owner adds their own keys in the same PR that introduces them
> (CLAUDE.md §5). Prefixes and ownership follow `conventions.md` §7. Access only through `get_redis()` (C4); RQ uses its
> own connection from `get_queue()`.

Rules for every key:

- Every key has a TTL. A key without a TTL must say why in the "TTL" column.
- Coordinates in keys are rounded to 2 decimals and formatted with `%.2f` (e.g. `weather:current:43.38:22.68`).
- Values are JSON strings unless the "Type" column says otherwise.

## C1 Musli

| Key | Type | TTL | Written by | Invalidation / notes |
|---|---|---|---|---|
| `auth:login:fails:{email_hash}` | integer counter | `LOGIN_LOCK_SECONDS` = 15 min, set on the first failure | login service, `INCR` before the password check, TTL set in the same atomic step | Failed attempts for one email (REQ-10). Deleted on a successful login and when the lock is set. |
| `auth:login:lock:{email_hash}` | string `"1"` | `LOGIN_LOCK_SECONDS` = 15 min | login service, when the counter reaches `LOGIN_MAX_FAILURES` = 3 | Exists = login refused with 423; `retry_after_seconds` is its remaining TTL. Expires by itself. |
| `auth:blacklist:{jti}` | string `"1"` | remaining lifetime of the token (`exp` − now) | logout, password change | Revoked token (REQ-11). Checked by `@login_required` and `verify_socket_token`. Needs no cleanup: it expires together with the token. |
| `email:sent:comment:{comment_id}` | string `"1"` | 1 day | `send_comment_email`, after the SMTP server accepted the mail | Marks a delivered comment email, so a retry or a job queued twice usually sends once (best effort: not written when Redis is down at that moment). The TTL is far longer than the retry window (about 100 s); it expires by itself. Not written when delivery fails or is refused for good. |
| `email:sent:role-decision:{request_id}` | string `"1"` | 1 day | `send_role_decision_email`, after the SMTP server accepted the mail | Same for the role decision email (REQ-18). |

`email_hash` = hex HMAC-SHA256 of the trimmed, lower-cased email, keyed with a key derived from `JWT_SECRET_KEY`, so key names
(and `redis-cli`) do not show emails and cannot be matched against a list of known emails without the secret. Changing `JWT_SECRET_KEY` changes every hash, so running counters and locks start over (the same change also logs everyone out).
Redis failure: login and logout fail closed (`503`), and the blacklist check refuses the request (same as
`websocket-events.md` §3).

## C2 Kiki

| Key | Type | TTL | Written by | Invalidation / notes |
|---|---|---|---|---|
| `cache:trails:popular` | string (JSON list of the 20 most popular trail summaries) | 5 min | `GET /api/trails/popular` on a cache miss | Deleted by `invalidate_trail_caches()`: trail created, updated or deleted, trail image changed, rating added or changed, favorite added or removed, user deleted (REQ-60, decisions W2, W5). |
| `cache:authors:top` | string (JSON list of the 50 best `TopAuthor` rows) | 10 min | `get_top_authors` on a cache miss | Deleted by the same `invalidate_trail_caches()` call. A changed user name shows after the TTL at the latest. |

## C3 Nikola

| Key / channel | Type | TTL | Written by | Invalidation / notes |
|---|---|---|---|---|
| `socketio` (pub/sub channel) | pub/sub | – (channel, not a stored key) | Flask-SocketIO in the web process and in workers | `websocket-events.md` §2 |

<!-- Further C3 keys, if any, are added by C3. -->

## C4 Vuk

| Key | Type | TTL | Written by | Invalidation / notes |
|---|---|---|---|---|
| `weather:current:{lat}:{lon}` | string (JSON `WeatherResult` without `status`) | `WEATHER_FRESH_TTL_S` = 30 min (REQ-38) | `get_weather` after a successful API call | Expires by TTL. Deleted only by `invalidate_weather_cache` when a trail's peak coordinates change (REQ-62). Shared by every trail with the same rounded peak. |
| `weather:stale:{lat}:{lon}` | string (same JSON) | `WEATHER_STALE_TTL_S` = 6 h (REQ-39) | `get_weather`, together with the fresh entry | Backup for display when the API is unavailable (REQ-42). Never used by the storm worker (decision K2). Same invalidation as above. |
| `weather:breaker:failures` | integer counter | 10 min (refreshed on every failure) | `get_weather`, storm worker | Consecutive API errors/timeouts. Deleted on a successful call. |
| `weather:breaker:open` | string `"1"` | `BREAKER_OPEN_S` = 60 s | breaker, when failures reach `BREAKER_FAILURE_THRESHOLD` or a probe fails | Exists = breaker open, no API calls (REQ-43). Expiry starts half-open. |
| `weather:breaker:tripped` | string `"1"` | 24 h (safety net only) | breaker, together with `open` | Exists without `open` = half-open. Deleted when the probe succeeds. The long TTL only stops a stuck state if every process dies mid-probe. |
| `weather:breaker:probe` | string (process id) | `WEATHER_TIMEOUT_S` + 5 s | `SET NX` by the one process that makes the half-open probe | Deleted after the probe; the TTL frees it if that process dies. |
| `storm:sent:{trail_id}:{event_type}:{date}` | string `"1"` | 48 h | storm worker, `SET NX` before notifying | One alert per trail, event and day (REQ-50, decision W1). `date` = UTC date of `starts_at`. Deleted only if `notify_followers` fails, so the next cycle retries. |
| `storm:scheduler:lock` | string (worker id) | `STORM_INTERVAL_MIN` − 1 min | storm worker, `SET NX` at the start of a cycle | Only one storm worker runs a cycle, even with several containers. Not deleted at the end, so the next cycle cannot start early. |
