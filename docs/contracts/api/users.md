# API: users, author requests, images

> **Status: DRAFT (T-0.7).** Owner: C1 Musli. Blueprints `engine/app/users/` (users, author requests, admin) and
> `engine/app/uploads/` (images). Envelope, errors and pagination follow `conventions.md`; the user object is in
> `auth.md`. REQ-14 – REQ-21, REQ-69.
> Every endpoint except `GET /api/images/{id}` requires a valid token (`401 UNAUTHORIZED` otherwise).

## Profile (REQ-20, REQ-21)

### PATCH `/api/users/me`: edit my profile

- Auth: logged in. Body: any subset of `first_name`, `last_name`, `email`, `birth_date`, `gender`, `country`, `street`,
  `street_number` (rules as in `auth.md`). `role` is never accepted (`422`).
- To change the password send both `current_password` and `password` (new). A wrong `current_password` is `422` on
  that field. Changing the password puts the current token on the blacklist, so the client must log in again.
  Known limit: tokens of other sessions stay valid until they expire (`JWT_ACCESS_TOKEN_EXPIRES`, 1 h by default).
  Changing the email also requires `current_password`.
- Response `200`: `{ "data": { "user": { ... } } }`.

| Status | Code | When |
|---|---|---|
| 409 | `CONFLICT` | New email already used by another account |
| 422 | `VALIDATION_ERROR` | Field rules, unknown field, only one of the two password fields |

### PUT `/api/users/me/avatar`: set my profile picture

- Auth: logged in. `multipart/form-data` with one file field `image`. JPEG, PNG or WebP, max 5 MB, type checked by content.
- Replaces the previous avatar (the old image is deleted). Response `200`: `{ "data": { "user": { ... } } }`.
- Errors: `413 PAYLOAD_TOO_LARGE`, `415 UNSUPPORTED_MEDIA_TYPE`, `422 VALIDATION_ERROR` (missing field or empty file).

### DELETE `/api/users/me/avatar`: remove my profile picture

- Auth: logged in. Response `204`. Idempotent (no avatar is also `204`).

## Author request (REQ-14)

Request object:

```json
{
  "id": 17,
  "status": "pending",
  "rejection_reason": null,
  "created_at": "2026-12-10T09:15:00Z",
  "reviewed_at": null
}
```

`status` ∈ `pending`, `approved`, `rejected`. Admin views add `user` (`{ "id", "first_name", "last_name", "email" }`)
and `reviewed_by` (admin id or `null`).

### POST `/api/users/me/author-request`: ask for the author role

- Auth: role `hiker`. Body: none. Response `201`: `{ "data": { "request": { ... } } }`.
- Emits `role_request.created` to `admins` after commit (`websocket-events.md` §5.1).
- A rejected request does not block a new one; a pending one does. Two requests at the same moment: the partial unique
  index `uq_role_requests_user_pending` lets one through and the other gets `409`.

| Status | Code | When |
|---|---|---|
| 403 | `FORBIDDEN` | Caller is already `author` or `admin` |
| 409 | `CONFLICT` | A pending request already exists |

### GET `/api/users/me/author-request`: my latest request

- Auth: logged in. Response `200`: `{ "data": { "request": { ... } } }` or `{ "data": { "request": null } }`.

## Admin (REQ-15 – REQ-19). Auth for all: role `admin`; others get `403 FORBIDDEN`.

### GET `/api/users`: list users (REQ-15)

- Query: `page`, `per_page`, `role` (`hiker` / `author` / `admin`), `q` (case-insensitive part of first name, last name or
  email), `sort` (`created_at`, `-created_at` default, `last_name`, `-last_name`).
- `q` is trimmed and at most 100 characters; a blank `q` is no filter; `%` and `_` match themselves. Rows with the same
  sort value are ordered by `id` (same direction), so pages never repeat or skip a user.
- Response `200`: paginated list of user objects.
- `422 VALIDATION_ERROR` for an invalid query value.

### DELETE `/api/users/{user_id}`: delete an account (REQ-16)

- Response `204`. The account and everything that belongs to it go with it (`conventions.md` §5): trails, logs, ratings,
  comments, favorites, follows, notifications, author requests, images. After the commit C1 calls
  `invalidate_trail_caches()` (C2) and `disconnect_user(user_id)` (C3, if the team agrees, see `websocket-events.md` §4);
  if C2 or C3 decline, the call is skipped. An admin deleting another admin is allowed; the last admin cannot be deleted
  (`403`). The service locks the admin rows first (`FOR NO KEY UPDATE`, so it never blocks the foreign-key checks of a
  request decision), so when two admins delete each other at the same moment the second is no longer an admin when its
  turn comes and gets `403`.
- The deleted user's token stops working at once (the user is loaded from the database on every request).

| Status | Code | When |
|---|---|---|
| 403 | `FORBIDDEN` | Admin tries to delete their own account |
| 404 | `NOT_FOUND` | User does not exist |

### GET `/api/admin/role-requests`: author requests (REQ-17, REQ-19)

- Query: `status` (`pending` default, `approved`, `rejected`, `all`), `page`, `per_page`. Oldest first for `pending`,
  newest first otherwise. Response `200`: paginated list of request objects (admin view).

### POST `/api/admin/role-requests/{request_id}/approve`: approve (REQ-17)

- Body: none (any body is ignored). The user's role becomes `author` (only if it is still `hiker`; an account that became
  `admin` meanwhile keeps its role). Response `200`: `{ "data": { "request": { ... } } }` (admin view).
- After commit: `role_request.reviewed` to `user:{id}` and `admins`; the email job `send_role_decision_email` is queued (REQ-18).

### POST `/api/admin/role-requests/{request_id}/reject`: reject (REQ-17)

- Body: `{ "reason": "Profile is incomplete." }`; `reason` required, trimmed, 1–500 characters, no control characters
  (one line); unknown fields are `422`.
- Response `200`: `{ "data": { "request": { ... } } }`. Same after-commit effects as approve.

| Status | Code | When |
|---|---|---|
| 400 | `BAD_REQUEST` | Reject without a body, or with a body that is not a JSON object (send `{ "reason": "..." }`); approve takes no body |
| 403 | `FORBIDDEN` | The deciding admin no longer exists (deleted while deciding) |
| 404 | `NOT_FOUND` | Request (or its requester) does not exist |
| 409 | `CONFLICT` | Request is not `pending` any more (decided already, e.g. by another admin). Made reliable by `SELECT ... FOR UPDATE` on the request row; the deciding admin row is locked `FOR KEY SHARE` first, then the requester, then the request |
| 422 | `VALIDATION_ERROR` | Missing or empty `reason` on reject |

## Images (decision O3)

### GET `/api/images/{image_id}`: image bytes

- Auth: **none** (the URL is used in `<img src>`, which cannot send a token). Image ids are not secret; every image
  belongs to public content (avatars, trails, comments, logs).
- Response `200` with the stored `Content-Type`, `Cache-Control: public, max-age=31536000, immutable`,
  `X-Content-Type-Options: nosniff` and `Content-Security-Policy: default-src 'none'`. A deleted image can stay in browser
  caches for up to a year (accepted). `404 NOT_FOUND` if the image does not exist.
- `ETag: "<image_id>"` is sent (images never change; a new upload gets a new id). A request with a matching
  `If-None-Match` gets `304` without a body and without reading the bytes from the database.
- The route lives in `engine/app/uploads/routes.py` (T-1.4). `image_id` must be 1 to 2147483647; anything else is `404`.
  Only `GET` (and `HEAD`) exist; other methods are `405`.
- There is no upload endpoint of its own. Other modules receive the file in their own endpoint and call
  `upload_image` (`module-interfaces.md`), which returns this URL.
