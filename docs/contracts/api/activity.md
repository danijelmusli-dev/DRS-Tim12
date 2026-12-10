# API: activity (traversal log, record, following, author profile)

> **Status: DRAFT (T-0.9).** Owner: C3 Nikola. Blueprints `engine/app/activity/`. Envelope, errors, status codes and
> pagination follow `conventions.md` (§2 – §4); only module-specific details are written here.
> Every endpoint requires `Authorization: Bearer <token>` (`@login_required`, C1). A missing, invalid, expired or
> blacklisted token always gives `401 UNAUTHORIZED` and is not repeated in the tables below.

## Log object

```json
{
  "id": 311,
  "trail": { "id": 42, "name": "Stara planina – uspon na Midžor" },
  "user": { "id": 8, "first_name": "Ana", "last_name": "Jović" },
  "traversed_on": "2026-12-09",
  "duration_min": 245,
  "distance_km": 14.2,
  "weather_condition": "snow",
  "image_url": null,
  "created_at": "2026-12-10T11:00:00Z",
  "updated_at": "2026-12-10T11:00:00Z"
}
```

`weather_condition` ∈ `sunny`, `cloudy`, `rain`, `snow`, `fog`.

## Log input (create and update)

Sent as `multipart/form-data` (needed for the optional image) or as JSON when there is no image.

| Field | Type | Rules |
|---|---|---|
| `traversed_on` | date `YYYY-MM-DD` | required; not later than today (UTC + 1 day tolerance) |
| `duration_hours` | integer | required; 0 – 168 |
| `duration_minutes` | integer | required; 0 – 59; total `duration_hours * 60 + duration_minutes` must be 1 – 10080 |
| `distance_km` | number | required; > 0 and ≤ 1000, at most 2 decimals |
| `weather_condition` | string | required; one of the five values |
| `image` | file | optional (multipart only); JPEG/PNG/WebP, ≤ 5 MB, checked by `upload_image` (C1) |
| `remove_image` | boolean | update only; `true` removes the current image |

The API takes hours and minutes (REQ-28 "sati i minuti") and stores minutes (`duration_min`).

---

## POST `/api/trails/{trail_id}/logs`: log a traversal

- Auth: any logged-in user (hiker, author or admin). REQ-28, REQ-34.
- Request: log input. Response `201`: `{ "data": <log object>, "meta": { "is_new_record": true } }`.
- Side effects, after commit: `notify_followers(trail_id, TRAIL_LOG, ..., event_key="trail_log:{log_id}",
  exclude_user_id=<author of the log>)` and `emit_to_trail(trail_id, "trail.log.created", ...)`. A failing notification or
  emit is logged and never fails the request (the log is already saved).

| Status | Code | When |
|---|---|---|
| 404 | `NOT_FOUND` | Trail does not exist |
| 413 | `PAYLOAD_TOO_LARGE` | Image over 5 MB |
| 415 | `UNSUPPORTED_MEDIA_TYPE` | Image not JPEG/PNG/WebP |
| 422 | `VALIDATION_ERROR` | Field rules above |

## GET `/api/trails/{trail_id}/logs`: logs of a trail

- Auth: logged in. REQ-30. Paginated (`page`, `per_page`), newest first (`traversed_on DESC, id DESC`).
- Response `200`:

```json
{ "data": [ { "...": "log object" } ], "meta": { "page": 1, "per_page": 20, "total": 37, "pages": 2 } }
```

| Status | Code | When |
|---|---|---|
| 404 | `NOT_FOUND` | Trail does not exist |

## GET `/api/trails/{trail_id}/record`: trail record

- Auth: logged in. REQ-31. The fastest traversal among all users, computed from the logs: minimum `duration_min`; tie →
  earlier `traversed_on`; tie → smaller `id`.
- Response `200`: `{ "data": <log object> }`, or `{ "data": null }` when the trail has no logs.

| Status | Code | When |
|---|---|---|
| 404 | `NOT_FOUND` | Trail does not exist |

## GET `/api/logs/me`: my logs

- Auth: logged in. REQ-29. Paginated, newest first. Optional filter `trail_id`.
- Response `200`: list of log objects + `meta`.

## GET `/api/logs/{log_id}`: one log

- Auth: logged in. Any logged-in user may read a log (logs are visible on the trail page, REQ-30).
- Response `200`: `{ "data": <log object> }`. Errors: `404 NOT_FOUND`.

## PATCH `/api/logs/{log_id}`: edit my log

- Auth: logged in, **owner of the log only** (not even an admin). REQ-29.
- Request: any subset of the log input fields; `duration_hours` and `duration_minutes` are sent together.
- Response `200`: `{ "data": <log object> }`. The record is recomputed on the next read.

| Status | Code | When |
|---|---|---|
| 403 | `FORBIDDEN` | Not the owner |
| 404 | `NOT_FOUND` | Log does not exist |
| 413 / 415 | | Image errors as in POST |
| 422 | `VALIDATION_ERROR` | Field rules |

## DELETE `/api/logs/{log_id}`: delete my log

- Auth: owner only. REQ-29. Response `204`. The log's image is deleted through C1's `delete_image`. Notifications that
  pointed to the log keep their text (`log_id` becomes `NULL`).
- Errors: `403 FORBIDDEN` (not the owner), `404 NOT_FOUND`.

> OPEN: should an admin be able to delete any log (moderation)? The spec only says "svoje zapise". Proposal: no.

---

## PUT `/api/trails/{trail_id}/follow`: follow a trail

- Auth: logged in. REQ-33. Idempotent: following an already followed trail returns the same result.
- Response `200`: `{ "data": { "trail_id": 42, "is_following": true, "follower_count": 5 } }`.
- Errors: `404 NOT_FOUND` (trail).

## DELETE `/api/trails/{trail_id}/follow`: stop following

- Auth: logged in. REQ-33. Idempotent. Response `200`: `{ "data": { "trail_id": 42, "is_following": false, "follower_count": 4 } }`.
- Errors: `404 NOT_FOUND` (trail).

> OPEN: `200` with a body instead of `204` so `<FollowButton>` gets the new count without a second request.

## GET `/api/trails/{trail_id}/follow`: my follow state

- Auth: logged in. Response `200`: `{ "data": { "trail_id": 42, "is_following": true, "follower_count": 5 } }`.
- Errors: `404 NOT_FOUND`.

## GET `/api/follows/me`: trails I follow

- Auth: logged in. REQ-33. Paginated, newest follow first.
- Response `200`:

```json
{
  "data": [ { "trail": { "id": 42, "name": "Stara planina – uspon na Midžor" }, "followed_at": "2026-12-01T08:00:00Z" } ],
  "meta": { "page": 1, "per_page": 20, "total": 1, "pages": 1 }
}
```

> OPEN: Plan rada used `/users/me/follows`; `/users/` is C1's blueprint, so C3 uses `/api/follows/me` to avoid editing
> another module's routes.

---

## GET `/api/authors/{author_id}`: author profile

- Auth: logged in. REQ-54. Static path `/api/authors/top` belongs to C2 and is matched first (`<int:author_id>` converter).
- Data: basic user data and join date (C1 user columns, read-only), `get_author_stats(author_id)` (C2) and the highest
  summit from the author's own traversal log (C3).
- Response `200`:

```json
{
  "data": {
    "id": 3,
    "first_name": "Jovan",
    "last_name": "Petrović",
    "avatar_url": "/api/images/77",
    "joined_at": "2026-09-14T10:00:00Z",
    "trail_count": 4,
    "avg_rating": 4.38,
    "rating_count": 21,
    "highest_summit": { "trail_id": 12, "trail_name": "Kopaonik – Pančićev vrh", "elevation_m": 2017 },
    "trails": [ { "id": 12, "name": "Kopaonik – Pančićev vrh", "difficulty": "medium", "avg_rating": 4.5 } ]
  }
}
```

- `avg_rating` is `null` and `rating_count` is `0` when the author has no ratings (decision O2).
- `highest_summit` is `null` when the author has not logged any traversal. It is the maximum peak elevation among trails in
  the **author's own log** (REQ-54), not among trails the author published; tie → the one logged first.

| Status | Code | When |
|---|---|---|
| 404 | `NOT_FOUND` | User does not exist or does not have the role `author` |

> OPEN: which "basic data" are public? Proposal: first name, last name, avatar, join date. Email, birth date and address
> are never shown to other users.

> OPEN: the `trails` list is not paginated here (an author has few trails). If C2's `get_author_stats` paginates, this
> endpoint follows it.
