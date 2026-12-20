# API: auth

> **Status: DRAFT (T-0.7).** Owner: C1 Musli. Blueprint `engine/app/auth/`. Envelope, errors and status codes follow
> `conventions.md`. REQ-08 – REQ-13, REQ-69, REQ-70.

## User object

Returned by register, login and `GET /api/auth/me`. Never contains `password_hash`.

```json
{
  "id": 5,
  "first_name": "Marko",
  "last_name": "Marković",
  "email": "marko@example.com",
  "birth_date": "1994-05-17",
  "gender": "male",
  "country": "Srbija",
  "street": "Knez Mihailova",
  "street_number": "12a",
  "role": "hiker",
  "avatar_url": null,
  "created_at": "2026-12-10T09:00:00Z"
}
```

`role` ∈ `hiker`, `author`, `admin`. `gender` ∈ `male`, `female`, `other`. `avatar_url` is `null` or `/api/images/{id}`.

## Field rules (server and client use the same rules, REQ-69)

| Field | Rule |
|---|---|
| `first_name`, `last_name` | required, trimmed, 1–50 characters |
| `email` | required, ASCII only, valid address, max 254, trimmed and stored lower-case; unique (the database `lower()` and Python `.lower()` agree only for ASCII) |
| `password` | required on register, 8–128 characters, at least one letter and one digit |
| `birth_date` | required, `YYYY-MM-DD`, not in the future, not before 1900-01-01 |
| `gender` | required, `male` / `female` / `other` |
| `country` | required, trimmed, 1–100 characters |
| `street` | required, trimmed, 1–150 characters |
| `street_number` | required, trimmed, 1–20 characters (e.g. `12a`, `bb`) |

Rejected in every text field and in the password: control characters, unpaired surrogates, invisible format characters
(zero-width, right-to-left override) and line or paragraph separators. Unknown fields are rejected (`422`).
The email local part has no leading, trailing or doubled dot and the last domain label is 2-63 letters. `birth_date`
must be written exactly `YYYY-MM-DD`.

## POST `/api/auth/register`: registration

- Auth: none. REQ-12, REQ-13. The new account always gets role `hiker`; a `role` field in the body is rejected.
- Body: all fields from the table above, including `password`.
- Response `201`: `{ "data": { "user": { ...user object } } }`. The user must log in afterwards (no token on register).

| Status | Code | When |
|---|---|---|
| 409 | `CONFLICT` | Email already registered |
| 422 | `VALIDATION_ERROR` | Field rules; `details` lists fields |

The password is hashed with argon2id before storing (REQ-70) and never returned or logged.

Accepted risk: register has no rate limit and hashes (about 64 MiB, 3 passes) before the unique check, so a flood of
requests costs CPU and memory. A Redis limiter can be added later; it is not in the spec.

## POST `/api/auth/login`: login

- Auth: none. REQ-08, REQ-09, REQ-10.
- Body: `{ "email": "marko@example.com", "password": "..." }`
- Response `200`:

```json
{
  "data": {
    "access_token": "eyJ...",
    "token_type": "Bearer",
    "expires_in": 3600,
    "user": { "...": "user object" }
  }
}
```

The JWT carries `sub` (user id as string), `jti`, `iat`, `exp` and the library's own `type`, `fresh`, `nbf`; no role or personal data. The role is read from the database on every
request, so an approved author request works immediately and a deleted user's token stops working immediately.

Failed-attempt rule (REQ-10). The email is trimmed and lower-cased first, so `A@x.com` and `a@x.com` share a counter.
Order of steps (the counter is raised **before** the password is checked, so parallel requests cannot all slip past
the limit):

1. If the lock key exists: `423 ACCOUNT_LOCKED`.
2. Raise the failure counter atomically (one Lua script or pipeline that also sets the TTL; a counter never exists without a TTL).
3. Verify the password. For an unknown email verify against a fixed dummy argon2id hash, so the response time does not
   reveal whether the account exists.
4. Success: delete the counter, issue the token. Failure: if the counter reached 3, set the lock (15 minutes) and delete
   the counter; answer `401` (or `423` if the lock was just set).

While blocked, even the correct password is refused. Unknown emails are counted too.

Known accepted risks: anyone who knows an email can lock that account for 15 minutes (including an admin); register's
`409 CONFLICT` shows which emails exist (mandated by `conventions.md` §3).

| Status | Code | When |
|---|---|---|
| 401 | `UNAUTHORIZED` | Wrong email or password (same generic message for both) |
| 422 | `VALIDATION_ERROR` | Missing or malformed `email` / `password` |
| 423 | `ACCOUNT_LOCKED` | Blocked; body has `error.retry_after_seconds` |
| 503 | `SERVICE_UNAVAILABLE` | Redis unreachable (login fails closed: the lockout cannot be checked) |

The third failed attempt already answers `423` (the lock was just set). Attempts that were counted beyond the limit
before the lock existed (parallel requests) are refused with `423` even when the password is correct. `password` is
only checked for presence and a maximum of 128 characters at login; the strength rules apply at registration. After a
successful login the stored hash is replaced when it uses weaker argon2 parameters than the current ones. Every
response of the auth endpoints carries `Cache-Control: no-store`.

```json
{ "error": { "code": "ACCOUNT_LOCKED", "message": "Too many failed attempts. Try again later.", "retry_after_seconds": 842 } }
```

## POST `/api/auth/logout`: logout

- Auth: logged in. REQ-11. Puts the token's `jti` on the Redis blacklist until the token's own expiry.
- Body: none. Response `204`.
- Afterwards every request and every WebSocket handshake with that token gets `401`.

## GET `/api/auth/me`: current user

- Auth: logged in. Response `200`: `{ "data": { "user": { ...user object } } }`.
- The client calls it after login and whenever `role_request.reviewed` arrives (`websocket-events.md` §5.2).

| Status | Code | When |
|---|---|---|
| 401 | `UNAUTHORIZED` | Missing, malformed, expired or blacklisted token, or the user no longer exists |

## Access rules for every other module

- `@login_required` answers `401 UNAUTHORIZED` for any token problem; `@role_required(...)` answers `403 FORBIDDEN` when
  the role read from the database is not allowed. Details in `module-interfaces.md` (C1).
- The client stores the token only through `features/auth/tokenStorage.ts`.
