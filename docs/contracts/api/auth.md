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
| `email` | required, valid address, max 254, stored lower-case; unique (case-insensitive) |
| `password` | required on register, 8–128 characters, at least one letter and one digit |
| `birth_date` | required, `YYYY-MM-DD`, not in the future, not before 1900-01-01 |
| `gender` | required, `male` / `female` / `other` |
| `country` | required, trimmed, 1–100 characters |
| `street` | required, trimmed, 1–150 characters |
| `street_number` | required, trimmed, 1–20 characters (e.g. `12a`, `bb`) |

Control characters are rejected in every text field. Unknown fields are rejected (`422`).

## POST `/api/auth/register`: registration

- Auth: none. REQ-12, REQ-13. The new account always gets role `hiker`; a `role` field in the body is rejected.
- Body: all fields from the table above, including `password`.
- Response `201`: `{ "data": { "user": { ...user object } } }`. The user must log in afterwards (no token on register).

| Status | Code | When |
|---|---|---|
| 409 | `CONFLICT` | Email already registered |
| 422 | `VALIDATION_ERROR` | Field rules; `details` lists fields |

The password is hashed with argon2id before storing (REQ-70) and never returned or logged.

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

The JWT carries only `sub` (user id as string), `jti`, `iat` and `exp`. The role is read from the database on every
request, so an approved author request works immediately and a deleted user's token stops working immediately.

Failed-attempt rule (REQ-10): every wrong email or wrong password increases a counter for that email. The 3rd failure
blocks the email for 15 minutes. While blocked, even the correct password is refused. A successful login clears the
counter. Unknown emails are counted too, so the response never reveals whether an account exists.

| Status | Code | When |
|---|---|---|
| 401 | `UNAUTHORIZED` | Wrong email or password (same generic message for both) |
| 422 | `VALIDATION_ERROR` | Missing or malformed `email` / `password` |
| 423 | `ACCOUNT_LOCKED` | Blocked; body has `error.retry_after_seconds` |
| 503 | `SERVICE_UNAVAILABLE` | Redis unreachable (login fails closed: the lockout cannot be checked) |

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
