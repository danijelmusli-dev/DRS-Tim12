# API: trails (trails, sections, tags, massifs)

> **Status: DRAFT (T-0.8).** Owner: C2 Kiki. Blueprint `engine/app/trails/`. Envelope, errors, status codes and
> pagination follow `conventions.md` (§2 – §4); only module-specific details are written here.
> Every endpoint requires `Authorization: Bearer <token>` (`@login_required`, C1). A missing, invalid, expired or
> blacklisted token always gives `401 UNAUTHORIZED` and is not repeated in the tables below.
> `{trail_id}` is an integer (Flask `<int:trail_id>`), so fixed paths such as `/api/trails/popular` never clash with it.

> OPEN: the spec does not say whether a visitor without an account may browse trails. Proposal: no, login is required
> everywhere (same as `api/activity.md`).

## Trail object

```json
{
  "id": 42,
  "name": "Stara planina – uspon na Midžor",
  "massif": { "id": 3, "name": "Stara planina" },
  "trail_type": "summit",
  "length_km": 14.2,
  "ascent_m": 980,
  "peak_elevation_m": 2169,
  "peak_lat": 43.3953,
  "peak_lon": 22.6783,
  "season": "summer",
  "start_time_of_day": "early_morning",
  "duration_min": 360,
  "difficulty": "hard",
  "group_size": 4,
  "equipment": "Planinarske cipele, vetrovka, 2 l vode",
  "sections": [
    { "position": 1, "description": "Od doma do sedla kroz bukovu šumu." },
    { "position": 2, "description": "Grebenom do vrha." }
  ],
  "tags": ["marked", "water_source"],
  "image_url": "/api/images/91",
  "author": { "id": 3, "first_name": "Jovan", "last_name": "Petrović" },
  "avg_rating": 4.5,
  "rating_count": 8,
  "favorites_count": 12,
  "my_rating": null,
  "is_favorite": false,
  "created_at": "2026-12-10T11:00:00Z",
  "updated_at": "2026-12-10T11:00:00Z"
}
```

- `avg_rating` is rounded to 2 decimals and is `null` when `rating_count` is `0`.
- `my_rating` and `is_favorite` describe the logged-in user.
- `image_url` is `null` until an image is uploaded.

**Trail summary** (lists): `id`, `name`, `massif`, `trail_type`, `length_km`, `ascent_m`, `peak_elevation_m`,
`difficulty`, `duration_min`, `image_url`, `author`, `avg_rating`, `rating_count`, `favorites_count`.

## Values

| Field | Values |
|---|---|
| `difficulty` | `easy` (laka), `medium` (srednja), `hard` (zahtevna) |
| `trail_type` | `loop` (kružna), `one_way` (jednosmerna), `summit` (uspon na vrh), `ridge` (grebenska), `riverside` (staza uz reku) |
| `season` | `spring`, `summer`, `autumn`, `winter`, `all_year` |
| `start_time_of_day` | `early_morning`, `morning`, `midday`, `afternoon` |
| `tags` | `marked`, `water_source`, `mountain_hut`, `child_friendly`, `pets_allowed` (REQ-23) |

> OPEN: `trail_type` holds the five examples from the spec, whose list ends with "..."; the team may add more.
> The spec does not give values for `season` and `start_time_of_day`; those above are a proposal.

## Trail input (create and update)

JSON. The image is uploaded separately (see "Trail image"). Every field is required except `tags`.

| Field | Type | Rules |
|---|---|---|
| `name` | string | 3 – 150 characters after trimming |
| `massif_id` | integer | existing massif |
| `trail_type` | string | value from the table |
| `length_km` | number | > 0 and ≤ 1000, at most 2 decimals |
| `ascent_m` | integer | 0 – 20000 |
| `peak_elevation_m` | integer | 0 – 9000 |
| `peak_lat` | number | -90 – 90 (REQ-24) |
| `peak_lon` | number | -180 – 180 (REQ-24) |
| `season` | string | value from the table |
| `start_time_of_day` | string | value from the table |
| `duration_min` | integer | 1 – 43200 (30 days); estimated duration |
| `difficulty` | string | value from the table |
| `group_size` | integer | 1 – 100; recommended group size |
| `equipment` | string | 1 – 2000 characters after trimming |
| `sections` | array | 1 – 50 items `{ "description": string, 1 – 2000 characters after trimming }`; array order gives `position` (from 1) |
| `tags` | array of strings | values from the table, no duplicates; default `[]` |

Unknown fields give `422`. `author_id` always comes from the token, never from the request.

> OPEN: the length, text and number limits are not in the spec; chosen as sanity bounds.

---

## GET `/api/trails`: list, search and filter

- Auth: logged in. REQ-23. Paginated.
- Query: `q` (case-insensitive part of the name, ≤ 150), `massif_id`, `difficulty`, `trail_type`,
  `sort` = `name`, `-name`, `created_at`, `-created_at` (default), `page`, `per_page`. Filters are combined with AND.
- `%`, `_` and `\` in `q` are matched literally (escaped in `ILIKE`).
- `q` is trimmed; an empty `q` is no filter. `q` and the filters are checked like the trail input (control characters in `q` give `422`).
- A page past the last one is `200` with `data: []` and the real `meta.total`. Summary fields: see "Trail summary" above (ratings and favorites are counted per trail, the same for every viewer).
- Trails with an equal sort value are ordered by `id` in the same direction, so pages never repeat or skip rows.
- Response `200`: `{ "data": [ <trail summary> ], "meta": { ... } }`.
- Errors: `422 VALIDATION_ERROR` (unknown filter value or sort; bad `page` or `per_page`, including `per_page`
  above 100, as the shared pagination helper does it).

## GET `/api/trails/{trail_id}`: trail details

- Auth: logged in. Response `200`: `{ "data": <trail object> }`.
- Errors: `404 NOT_FOUND`.

The weather, logs and follow state of the trail page come from their own endpoints (`weather.md`, `activity.md`).

## POST `/api/trails`: create a trail

- Auth: role `author` (REQ-22). Request: trail input. Response `201`: `{ "data": <trail object> }`.
- Side effect, after commit: `invalidate_trail_caches()`.

| Status | Code | When |
|---|---|---|
| 403 | `FORBIDDEN` | Logged in but not an author |
| 422 | `VALIDATION_ERROR` | Field rules above |

## PUT `/api/trails/{trail_id}`: update a trail

- Auth: the author who published it (REQ-25). Request: complete trail input (sections and tags are replaced).
  Response `200`: `{ "data": <trail object> }`.
- Side effects, after commit: `invalidate_trail_caches()`; when `peak_lat` or `peak_lon` changed,
  `invalidate_weather_cache(lat, lon)` (C4) for the old and for the new location (REQ-62).

> `invalidate_weather_cache` does not exist yet (C4). Until T-2.9 adds it and the call, moving the peak invalidates
> no weather cache; there is no weather cache either.

| Status | Code | When |
|---|---|---|
| 403 | `FORBIDDEN` | Not the author of this trail |
| 404 | `NOT_FOUND` | Trail does not exist |
| 422 | `VALIDATION_ERROR` | Field rules above |

## DELETE `/api/trails/{trail_id}`: delete a trail

- Auth: the author who published it (REQ-25). Response `204`.
- The database cascades to sections, tag links, ratings, comments, favorites, follows, traversal logs and trail notifications
  (`conventions.md` §5).
- Before the delete: read the URLs of the comment images and, with `get_trail_log_image_urls(trail_id)` (C3,
  expected), of the log images, because the cascade removes those rows without passing through any service.
- Side effects, after commit: `delete_image` (C1) for the trail image, the comment images and the log images, then
  `invalidate_trail_caches()`. A failed delete therefore leaves no row pointing to a removed image.
- Errors: `403 FORBIDDEN` (not the author), `404 NOT_FOUND`.

> C3 confirmed `get_trail_log_image_urls` (MSG-020). The function and the call arrive with T-2.10; until then there are
> no traversal logs and no log images.

## Trail image

### PUT `/api/trails/{trail_id}/image`: upload or replace

- Auth: the author of the trail. Request: `multipart/form-data` with the file field `image` (JPEG/PNG/WebP, ≤ 5 MB,
  checked by `upload_image`, C1). The old image is deleted. Response `200`: `{ "data": { "image_url": "/api/images/91" } }`.
- Side effect, after commit: `invalidate_trail_caches()` (cached lists contain `image_url`).

| Status | Code | When |
|---|---|---|
| 403 | `FORBIDDEN` | Not the author of this trail |
| 404 | `NOT_FOUND` | Trail does not exist |
| 413 | `PAYLOAD_TOO_LARGE` | Image over 5 MB |
| 415 | `UNSUPPORTED_MEDIA_TYPE` | Not JPEG/PNG/WebP |
| 422 | `VALIDATION_ERROR` | No file |

### DELETE `/api/trails/{trail_id}/image`

- Auth: the author of the trail. Response `204` (also when there was no image).
- Side effect after a change: `invalidate_trail_caches()`.
- Errors: `403 FORBIDDEN`, `404 NOT_FOUND`.

> OPEN: REQ-23 lists the trail image among the fields. Proposal: it is optional, because creating a trail is a JSON
> request and the image is attached right after it.

## GET `/api/massifs`: list of massifs

- Auth: logged in. Not paginated, ordered by name. Response `200`: `{ "data": [ { "id": 3, "name": "Stara planina" } ] }`.

> OPEN: the spec does not say who maintains massifs. Proposal: a fixed list inserted by a T-1.5 data migration
> (starting with the spec's examples Stara planina, Kopaonik, Tara, Zlatibor); no endpoint creates or edits them.
