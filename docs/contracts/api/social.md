# API: social (ratings, comments, favorites, popular trails, top authors)

> **Status: DRAFT (T-0.8).** Owner: C2 Kiki. Blueprint `engine/app/social/`. Envelope, errors, status codes and
> pagination follow `conventions.md` (§2 – §4); only module-specific details are written here.
> Every endpoint requires `Authorization: Bearer <token>` (`@login_required`, C1). A missing, invalid, expired or
> blacklisted token always gives `401 UNAUTHORIZED` and is not repeated in the tables below.
> `{trail_id}` and `{author_id}` are integers (Flask `<int:trail_id>`, `<int:author_id>`), so `/api/trails/popular`
> and `/api/authors/top` never clash with them.
> "Trail summary" is defined in `trails.md`. Paginated lists answer `422 VALIDATION_ERROR` to a bad `page` or
> `per_page` (including `per_page` above 100).

## Ratings

### PUT `/api/trails/{trail_id}/rating`: rate or change my rating

- Auth: any logged-in user except the author of the trail (REQ-26, decision K1). One rating per user and trail.
- Request: `{ "value": 4 }` (integer 1 – 5).
- Response `200`: `{ "data": { "trail_id": 42, "my_rating": 4, "avg_rating": 4.38, "rating_count": 8 } }`.
- Side effect, after commit: `invalidate_trail_caches()`.

| Status | Code | When |
|---|---|---|
| 403 | `FORBIDDEN` | The user is the author of the trail |
| 404 | `NOT_FOUND` | Trail does not exist |
| 422 | `VALIDATION_ERROR` | `value` missing or not a whole number from 1 to 5 |

The current value is in the trail object (`my_rating`). There is no endpoint that removes a rating (not in the spec).

## Comments

### Comment object

```json
{
  "id": 77,
  "trail_id": 42,
  "user": { "id": 8, "first_name": "Ana", "last_name": "Jović" },
  "title": "Odlična staza",
  "text": "Vidici sa grebena su sjajni.",
  "image_url": null,
  "created_at": "2026-12-10T11:00:00Z"
}
```

### GET `/api/trails/{trail_id}/comments`: comments of a trail

- Auth: logged in. Paginated, newest first (`created_at`, then `id`, both descending).
  Response `200`: `{ "data": [ <comment> ], "meta": { ... } }`.
- Errors: `404 NOT_FOUND` (trail).

### POST `/api/trails/{trail_id}/comments`: add a comment

- Auth: any logged-in user, including the author of the trail (REQ-52, decision K1).
- Request: `multipart/form-data` (with an image) or JSON (without one).

| Field | Type | Rules |
|---|---|---|
| `title` | string | required, 1 – 150 characters after trimming |
| `text` | string | required, 1 – 5000 characters after trimming |
| `image` | file | optional (multipart only); JPEG/PNG/WebP, ≤ 5 MB, checked by `upload_image` (C1) |

- Response `201`: `{ "data": <comment> }`.
- Side effect, after commit: `enqueue_comment_email(comment_id)` (C1, REQ-53), only when the commenter is not the author
  of the trail. A failure to enqueue is logged and never fails the request (the comment is already saved).

| Status | Code | When |
|---|---|---|
| 404 | `NOT_FOUND` | Trail does not exist |
| 413 | `PAYLOAD_TOO_LARGE` | Image over 5 MB |
| 415 | `UNSUPPORTED_MEDIA_TYPE` | Image not JPEG/PNG/WebP |
| 422 | `VALIDATION_ERROR` | Field rules above |

There are no endpoints to edit or delete a comment (not in the spec).

## Favorites

### PUT `/api/trails/{trail_id}/favorite`: add to my favorites

- Auth: logged in (REQ-27, REQ-32, decision K1). Idempotent: a repeated call changes nothing.
- Response `200`: `{ "data": { "trail_id": 42, "is_favorite": true, "favorites_count": 13 } }`.
- Side effect, after a change: `invalidate_trail_caches()`.
- Errors: `404 NOT_FOUND` (trail).

### DELETE `/api/trails/{trail_id}/favorite`: remove from my favorites

- Auth: logged in. Idempotent. Response `200`:
  `{ "data": { "trail_id": 42, "is_favorite": false, "favorites_count": 12 } }`.
- Side effect, after a change: `invalidate_trail_caches()`.
- Errors: `404 NOT_FOUND` (trail).

### GET `/api/favorites/me`: my favorite trails

- Auth: logged in. REQ-32. Paginated, newest favorite first (`created_at` of the favorite, then trail id, both
  descending).
- Response `200`: `{ "data": [ <trail summary> ], "meta": { ... } }`.

## GET `/api/trails/popular`: most popular trails

- Auth: logged in. REQ-57. Query: `limit` (default 10, 1 – 20). Not paginated.
- Order (decision O1): number of favorites, then average rating (trails without ratings last), then newest, then
  highest id.
- Response `200`: `{ "data": [ <trail summary> ] }`.
- Cached in `cache:trails:popular` (`redis-keys.md`). When Redis is unreachable the list is read from the database.
- Errors: `422 VALIDATION_ERROR` (`limit`).

## GET `/api/authors/top`: top authors

- Auth: logged in. REQ-58. Query: `limit` (default 5, 1 – 50). Not paginated. The data is `get_top_authors(limit)`.
- Order (decision O2): average of all ratings over all trails of the author, then number of ratings, then author id.
  Authors without ratings are not listed.
- Response `200`:

```json
{
  "data": [
    { "author_id": 3, "first_name": "Jovan", "last_name": "Petrović", "avg_rating": 4.38, "rating_count": 21 }
  ]
}
```

- Cached in `cache:authors:top` (`redis-keys.md`). When Redis is unreachable the list is read from the database.
- Errors: `422 VALIDATION_ERROR` (`limit`).

`GET /api/authors/{author_id}` (author profile) belongs to C3 (`activity.md`).
