# API and platform conventions

> **Status: CONFIRMED (T-0.10).** Written in T-0.1 from scratch (decision D-04); confirmed by the owner, C4 Vuk. A change
> is a PR approved by every affected member (CLAUDE.md §5).
> Applies to every module. Module-specific details go in `api/<module>.md`.

## 1. REST basics

- Base path: `/api`. JSON only (`Content-Type: application/json`), except image upload (`multipart/form-data`) and PDF/image download.
- Field names in JSON: `snake_case`. Dates: ISO 8601 (`2026-12-03`), timestamps: ISO 8601 UTC (`2026-12-03T10:15:00Z`).
- Auth: `Authorization: Bearer <access_token>`. Access token only (no refresh token); lifetime from config (`JWT_ACCESS_TOKEN_EXPIRES`).
- Resource IDs are integers.

## 2. Response envelope

Success:

```json
{ "data": { ... } }
```

Success with a list:

```json
{ "data": [ ... ], "meta": { "page": 1, "per_page": 20, "total": 134, "pages": 7 } }
```

Error (never stack traces, SQL or internal messages):

```json
{ "error": { "code": "VALIDATION_ERROR", "message": "Human readable summary", "details": { "email": ["Not a valid email."] } } }
```

`details` is present only for validation errors (field → list of messages).

## 3. Status codes and error codes

| HTTP | `error.code` | When |
|---|---|---|
| 200 | – | Successful read or update |
| 201 | – | Resource created |
| 202 | – | Background job accepted (e.g. PDF report) |
| 204 | – | Successful delete (empty body) |
| 400 | `BAD_REQUEST` | Malformed JSON or request |
| 401 | `UNAUTHORIZED` | Missing, invalid, expired or blacklisted token; wrong credentials |
| 403 | `FORBIDDEN` | Logged in but wrong role or not the owner |
| 404 | `NOT_FOUND` | Resource does not exist |
| 405 | `METHOD_NOT_ALLOWED` | HTTP method not supported by the URL; response has an `Allow` header |
| 409 | `CONFLICT` | Unique constraint (e.g. email taken, pending author request exists) |
| 413 | `PAYLOAD_TOO_LARGE` | Image over 5 MB |
| 415 | `UNSUPPORTED_MEDIA_TYPE` | Image not JPEG/PNG/WebP |
| 422 | `VALIDATION_ERROR` | Field validation failed |
| 423 | `ACCOUNT_LOCKED` | Login blocked after 3 failed attempts (REQ-10); response includes `retry_after_seconds` |
| 500 | `INTERNAL_ERROR` | Unexpected error (details only in server log) |
| 503 | `SERVICE_UNAVAILABLE` | A dependency (PostgreSQL, Redis, the job queue) is temporarily unreachable; the client may retry later. Every Redis error maps here (not only connection loss), so auth checks fail closed |

Weather endpoint never returns 5xx because of the weather API (REQ-44): it returns 200 with `status: ok | stale | unavailable`.

## 4. Pagination, filtering, sorting

- Query params: `page` (default 1), `per_page` (default 20, max 100).
- Filters as plain query params (e.g. `?massif_id=3&difficulty=hard&q=midzor`). Sorting: `sort=<field>` / `sort=-<field>`.
- Shared helper lives in `engine/app/common/` (C4).

## 5. ON DELETE policy

| Parent deleted | Child rows | Rule |
|---|---|---|
| User (admin deletes account, REQ-16) | their trails, traversal logs, ratings, comments, favorites, follows, notifications, author requests, images | `CASCADE` |
| Trail (owner deletes, REQ-25) | steps, tag links, ratings, comments, favorites, follows, traversal logs, trail notifications | `CASCADE` |
| Report (admin) | – | Reports keep `created_by` with `SET NULL` |

- An admin cannot delete their own account (403).
- Images are referenced by URL, not by a foreign key, so no cascade reaches them: after the commit the module that
  dropped the reference removes the image with `delete_image` (C1), e.g. C2 for a deleted trail's images.
- Every delete that changes ratings, trails or favorites triggers the cache invalidation listed in `redis-keys.md` (REQ-60).
  Cascades bypass C2's services, so after deleting a user C1 calls `invalidate_trail_caches()` (C2, `module-interfaces.md`).
- Each owner states the exact FK rule for their tables in `db-schema.md`.

## 6. Background jobs (RQ)

- Queue access only via `get_queue()` (C4, `engine/app/infra/queue.py`).
- Defaults: job timeout 60 s (PDF 180 s), `Retry(max=3, interval=[10, 30, 60])` for email jobs, no retry for PDF (failed status is stored in `reports`).
- Jobs receive IDs, never ORM objects or secrets; the job loads data itself.
- Jobs must be idempotent where a retry could duplicate an effect.

## 7. Redis key prefixes

| Prefix | Used for | Owner |
|---|---|---|
| `auth:` | failed logins, lockouts, token blacklist | C1 |
| `email:` | markers of delivered emails (one email per comment or decision) | C1 |
| `cache:` | popular trails, top authors | C2 |
| `weather:` | weather cache (fresh, stale), circuit breaker | C4 |
| `storm:` | storm dedupe keys, scheduler lock | C4 |
| `socketio` channel | Flask-SocketIO message queue | C3 |

Every key has a TTL unless `redis-keys.md` says why not. Redis access only via `get_redis()` (C4).

## 8. Configuration

All settings come from environment variables read in `config.py` (C4); `.env.example` lists every variable with an empty
value or a safe non-secret default. No secret has a default in code.
