# Database schema

> **Status: DRAFT.** PostgreSQL (REQ-06, REQ-71). Each owner writes their own tables (T-0.7 – T-0.10); the ERD is added when
> every section exists. FK `ON DELETE` rules follow `conventions.md` §5. Other modules may run read-only queries only on
> columns listed here (CLAUDE.md §5).

Common rules for C3 tables: integer identity primary keys; timestamps `TIMESTAMPTZ` stored in UTC with `DEFAULT now()`;
enumerations are `VARCHAR` + `CHECK` (no native PostgreSQL `ENUM`, so adding a value is a simple migration).

<!-- Sections of C2 and C4 are added by their owners. -->

## C1 Musli

Common rules as above (identity PKs, `TIMESTAMPTZ` UTC with `DEFAULT now()`, enumerations as `VARCHAR` + `CHECK`).

### `users` — accounts (REQ-12, REQ-13, REQ-20, REQ-21)

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `id` | `INTEGER GENERATED ALWAYS AS IDENTITY` | no | | PK |
| `first_name` | `VARCHAR(50)` | no | | |
| `last_name` | `VARCHAR(50)` | no | | |
| `email` | `VARCHAR(254)` | no | | Stored lower-case |
| `password_hash` | `VARCHAR(255)` | no | | argon2id (REQ-70). Never selected by other modules, never logged |
| `birth_date` | `DATE` | no | | |
| `gender` | `VARCHAR(16)` | no | | `male`, `female`, `other` |
| `country` | `VARCHAR(100)` | no | | |
| `street` | `VARCHAR(150)` | no | | |
| `street_number` | `VARCHAR(20)` | no | | |
| `role` | `VARCHAR(16)` | no | `'hiker'` | `hiker`, `author`, `admin` |
| `avatar_url` | `VARCHAR(512)` | yes | `NULL` | `/api/images/{id}` returned by `upload_image` |
| `created_at` | `TIMESTAMPTZ` | no | `now()` | "Joined the platform" date (REQ-54) |
| `updated_at` | `TIMESTAMPTZ` | no | `now()` | Set by the ORM on every update (raw SQL updates do not touch it) |

Constraints:

- `uq_users_email`: `UNIQUE (email)`
- `ck_users_email_lowercase`: `CHECK (email = lower(email))`
- `ck_users_gender`: `CHECK (gender IN ('male','female','other'))`
- `ck_users_role`: `CHECK (role IN ('hiker','author','admin'))`

Indexes: `ix_users_role_created_at` on `(role, created_at DESC)` (admin list and counts, REQ-15, REQ-55).

Other modules may read (read-only): `users.id`, `first_name`, `last_name`, `email`, `role`, `avatar_url`, `created_at`.
Never `password_hash`. Writes only through C1's functions. Admin accounts are created by the seed script (REQ-13: the
registration always creates a hiker).

### `role_requests` — author role requests (REQ-14, REQ-17, REQ-19)

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `id` | `INTEGER GENERATED ALWAYS AS IDENTITY` | no | | PK |
| `user_id` | `INTEGER` | no | | Requester. FK → `users.id` `ON DELETE CASCADE` |
| `status` | `VARCHAR(16)` | no | `'pending'` | `pending`, `approved`, `rejected` |
| `rejection_reason` | `VARCHAR(500)` | yes | `NULL` | Required when `rejected` |
| `reviewed_by` | `INTEGER` | yes | `NULL` | Admin. FK → `users.id` `ON DELETE SET NULL` |
| `reviewed_at` | `TIMESTAMPTZ` | yes | `NULL` | |
| `created_at` | `TIMESTAMPTZ` | no | `now()` | |

Constraints:

- `ck_role_requests_status`: `CHECK (status IN ('pending','approved','rejected'))`
- `ck_role_requests_decision`: `CHECK ((status = 'pending' AND reviewed_at IS NULL AND rejection_reason IS NULL) OR (status = 'approved' AND reviewed_at IS NOT NULL AND rejection_reason IS NULL) OR (status = 'rejected' AND reviewed_at IS NOT NULL AND rejection_reason IS NOT NULL))`

Indexes:

- `uq_role_requests_user_pending`: partial `UNIQUE (user_id) WHERE status = 'pending'`: one pending request per user,
  enforced by the database (a double click cannot create two).
- `ix_role_requests_status_created_at` on `(status, created_at)`: admin list.

### `images` — image storage (decision O3, REQ-21, REQ-23, REQ-28, REQ-52)

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `id` | `INTEGER GENERATED ALWAYS AS IDENTITY` | no | | PK; public URL is `/api/images/{id}` |
| `owner_id` | `INTEGER` | no | | Uploader. FK → `users.id` `ON DELETE CASCADE` (conventions §5) |
| `content_type` | `VARCHAR(16)` | no | | `image/jpeg`, `image/png`, `image/webp`; detected from the bytes, not from the upload header |
| `size_bytes` | `INTEGER` | no | | |
| `data` | `BYTEA` | no | | The image |
| `created_at` | `TIMESTAMPTZ` | no | `now()` | |

Constraints:

- `ck_images_content_type`: `CHECK (content_type IN ('image/jpeg','image/png','image/webp'))`
- `ck_images_size_bytes`: `CHECK (size_bytes BETWEEN 1 AND 5242880)` (5 MB, REQ-21)

Indexes: `ix_images_owner_id` on `(owner_id)`.

Other tables keep the **URL** returned by `upload_image` (`VARCHAR(512)`), not a foreign key. This confirms C3's OPEN note in
`trail_logs`: `image_url` stays. Consequence: the database does not remove an image when the row that shows it is
deleted. The module that owns that row calls `delete_image(url)` when it deletes or replaces the image. Images of a
deleted user go with the user (`owner_id` cascade).

> Accepted risk: no per-user storage limit yet (every registered user may upload images of up to 5 MB repeatedly).
> A per-user cap can be added in `upload_image` later.

> OPEN (C2, C3): images of a trail, its comments and its logs belong to different uploaders, so deleting a trail does not
> delete them by cascade. In T-0.8 C2 deletes the trail's images and its comments' images through `delete_image` in its
> delete service; only log images (C3) of other users stay until their owner is deleted. Acceptable for now (storage
> only); a cleanup job can be added later.


## C2 Kiki

Common rules as for C3: integer identity primary keys, `TIMESTAMPTZ` in UTC with `DEFAULT now()`, enumerations are
`VARCHAR` + `CHECK`. Assumed parent table (owned by C1, expected, owner confirms): `users(id, first_name, last_name, role)`.

### `massifs` — mountain massifs (REQ-23)

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `id` | `INTEGER GENERATED ALWAYS AS IDENTITY` | no | | PK |
| `name` | `VARCHAR(100)` | no | | `uq_massifs_name`: `UNIQUE (name)` |

### `trails` (REQ-22 – REQ-25)

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `id` | `INTEGER GENERATED ALWAYS AS IDENTITY` | no | | PK |
| `author_id` | `INTEGER` | no | | FK → `users.id` `ON DELETE CASCADE` |
| `massif_id` | `INTEGER` | no | | FK → `massifs.id` `ON DELETE RESTRICT` |
| `name` | `VARCHAR(150)` | no | | |
| `trail_type` | `VARCHAR(32)` | no | | `loop`, `one_way`, `summit`, `ridge`, `riverside` |
| `length_km` | `NUMERIC(6,2)` | no | | |
| `ascent_m` | `INTEGER` | no | | Total ascent |
| `peak_elevation_m` | `INTEGER` | no | | Highest point above sea level |
| `peak_lat` | `DOUBLE PRECISION` | no | | Coordinates of the highest point (REQ-24) |
| `peak_lon` | `DOUBLE PRECISION` | no | | |
| `season` | `VARCHAR(32)` | no | | `spring`, `summer`, `autumn`, `winter`, `all_year` |
| `start_time_of_day` | `VARCHAR(32)` | no | | `early_morning`, `morning`, `midday`, `afternoon` |
| `duration_min` | `INTEGER` | no | | Estimated duration in minutes |
| `difficulty` | `VARCHAR(32)` | no | | `easy`, `medium`, `hard` |
| `group_size` | `INTEGER` | no | | Recommended group size |
| `equipment` | `VARCHAR(2000)` | no | | Required equipment |
| `image_url` | `VARCHAR(512)` | yes | `NULL` | URL returned by `upload_image` (C1) |
| `created_at` | `TIMESTAMPTZ` | no | `now()` | |
| `updated_at` | `TIMESTAMPTZ` | no | `now()` | Set on every update |

Constraints: one `CHECK` per enumeration column (`ck_trails_<column>`) and per range in `api/trails.md`
(`length_km`, `ascent_m`, `peak_elevation_m`, `peak_lat`, `peak_lon`, `duration_min`, `group_size`).

`updated_at` is also set when only the sections or tags change (the update service sets it).

Indexes: `ix_trails_author_id`, `ix_trails_massif_id`, `ix_trails_created_at`.

### `trail_sections` — route description by sections (REQ-23)

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `id` | `INTEGER GENERATED ALWAYS AS IDENTITY` | no | | PK |
| `trail_id` | `INTEGER` | no | | FK → `trails.id` `ON DELETE CASCADE` |
| `position` | `INTEGER` | no | | Order of the section, from 1 |
| `description` | `VARCHAR(2000)` | no | | |

`uq_trail_sections_trail_id_position`: `UNIQUE (trail_id, position) DEFERRABLE INITIALLY DEFERRED` (checked at commit,
so the sections of a trail can be replaced in one transaction).

### `tags` — the extra tags a trail can have (REQ-23)

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `id` | `INTEGER GENERATED ALWAYS AS IDENTITY` | no | | PK |
| `code` | `VARCHAR(32)` | no | | `marked`, `water_source`, `mountain_hut`, `child_friendly`, `pets_allowed` |

`uq_tags_code`: `UNIQUE (code)`; `ck_tags_code` allows only the five values (no free text). The five rows and the massifs
are inserted by a data migration in T-1.5 (the API shows and accepts the `code`).

### `trail_tags` — tags of a trail

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `trail_id` | `INTEGER` | no | | FK → `trails.id` `ON DELETE CASCADE` |
| `tag_id` | `INTEGER` | no | | FK → `tags.id` `ON DELETE CASCADE` |

PK `pk_trail_tags` on `(trail_id, tag_id)`.

### `ratings` (REQ-26)

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `user_id` | `INTEGER` | no | | FK → `users.id` `ON DELETE CASCADE` |
| `trail_id` | `INTEGER` | no | | FK → `trails.id` `ON DELETE CASCADE` |
| `value` | `INTEGER` | no | | `ck_ratings_value`: `CHECK (value BETWEEN 1 AND 5)` |
| `created_at` | `TIMESTAMPTZ` | no | `now()` | |
| `updated_at` | `TIMESTAMPTZ` | no | `now()` | Set when the value changes |

PK `pk_ratings` on `(user_id, trail_id)` (one rating per user and trail); `ix_ratings_trail_id`. That the author does not
rate their own trail (decision K1) is checked in the service. The ORM `onupdate` does not fire for
`INSERT ... ON CONFLICT DO UPDATE`, so an upsert sets `updated_at` explicitly.

### `comments` (REQ-52, REQ-53)

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `id` | `INTEGER GENERATED ALWAYS AS IDENTITY` | no | | PK |
| `user_id` | `INTEGER` | no | | FK → `users.id` `ON DELETE CASCADE` |
| `trail_id` | `INTEGER` | no | | FK → `trails.id` `ON DELETE CASCADE` |
| `title` | `VARCHAR(150)` | no | | |
| `text` | `VARCHAR(5000)` | no | | |
| `image_url` | `VARCHAR(512)` | yes | `NULL` | URL returned by `upload_image` (C1) |
| `created_at` | `TIMESTAMPTZ` | no | `now()` | |

`ix_comments_trail_created` on `(trail_id, created_at DESC, id DESC)`.

C1's comment email job reads `id`, `user_id`, `trail_id`, `title`, `text` and `trails.name`, `trails.author_id` (read-only).

### `favorites` (REQ-27, REQ-32)

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `user_id` | `INTEGER` | no | | FK → `users.id` `ON DELETE CASCADE` |
| `trail_id` | `INTEGER` | no | | FK → `trails.id` `ON DELETE CASCADE` |
| `created_at` | `TIMESTAMPTZ` | no | `now()` | |

PK `pk_favorites` on `(user_id, trail_id)`; `ix_favorites_trail_id`.

Columns other modules may read: `trails.id`, `trails.name`, `trails.author_id`, `trails.massif_id`,
`trails.peak_elevation_m`, `trails.peak_lat`, `trails.peak_lon`, `massifs.id`, `massifs.name`, `comments.id`, `comments.user_id`,
`comments.trail_id`, `comments.title`, `comments.text`.

## C3 Nikola

Assumed parent tables (owned by others, expected, owner confirms): `users(id)` (C1), `trails(id)` (C2).

### `trail_logs` — traversal log (REQ-28 – REQ-31, REQ-54)

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `id` | `INTEGER GENERATED ALWAYS AS IDENTITY` | no | | PK |
| `user_id` | `INTEGER` | no | | FK → `users.id` `ON DELETE CASCADE` |
| `trail_id` | `INTEGER` | no | | FK → `trails.id` `ON DELETE CASCADE` |
| `traversed_on` | `DATE` | no | | Date of the traversal. Not in the future (checked in the service, UTC + 1 day tolerance for time zones) |
| `duration_min` | `INTEGER` | no | | Traversal time in minutes; the API takes hours + minutes and stores minutes |
| `distance_km` | `NUMERIC(6,2)` | no | | Distance actually walked |
| `weather_condition` | `VARCHAR(16)` | no | | One of `sunny`, `cloudy`, `rain`, `snow`, `fog` (REQ-28) |
| `image_url` | `VARCHAR(512)` | yes | `NULL` | Optional photo, URL returned by `upload_image` (C1) |
| `created_at` | `TIMESTAMPTZ` | no | `now()` | |
| `updated_at` | `TIMESTAMPTZ` | no | `now()` | Set on every update |

Constraints:

- `ck_trail_logs_duration_min`: `CHECK (duration_min BETWEEN 1 AND 10080)` (1 minute – 7 days)
- `ck_trail_logs_distance_km`: `CHECK (distance_km > 0 AND distance_km <= 1000)`
- `ck_trail_logs_weather_condition`: `CHECK (weather_condition IN ('sunny','cloudy','rain','snow','fog'))`

Indexes:

- `ix_trail_logs_trail_record` on `(trail_id, duration_min, traversed_on, id)`: trail record = first row (REQ-31)
- `ix_trail_logs_trail_date` on `(trail_id, traversed_on DESC, id DESC)`: log list of a trail (REQ-30)
- `ix_trail_logs_user_trail` on `(user_id, trail_id)`: "my logs", highest summit (REQ-29, REQ-54)

Derived values (never stored, computed from rows, so editing or deleting a log changes them immediately):

- **Trail record:** the fastest traversal among ALL users: minimum `duration_min`; tie → earlier `traversed_on`; tie →
  smaller `id`. No logs → no record.
- **Highest summit of a user:** the maximum `trails.peak_elevation_m` among the trails that appear in the user's own
  `trail_logs`; tie → the trail logged first (earlier `traversed_on`, then smaller log `id`). No logs → none.

> OPEN: the duration and distance limits (1 min – 7 days, 0 – 1000 km) are not in the spec; chosen as sanity bounds.

> OPEN: images are in the database (decision O3), but this table stores the URL that `upload_image` returns
> (work-split signature `upload_image(file) -> url`). If C1 returns an image id instead, this becomes
> `image_id INTEGER NULL` FK → `images.id` `ON DELETE SET NULL`. C1 confirms.

### `follows` — trail following (REQ-33, REQ-34, REQ-45)

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `user_id` | `INTEGER` | no | | FK → `users.id` `ON DELETE CASCADE` |
| `trail_id` | `INTEGER` | no | | FK → `trails.id` `ON DELETE CASCADE` |
| `created_at` | `TIMESTAMPTZ` | no | `now()` | |

- PK `pk_follows` on `(user_id, trail_id)` (one follow per user and trail; a repeated follow is a no-op).
- `ix_follows_trail_id` on `(trail_id)`: followers of a trail, `get_followed_trails` (storm worker).

Following is allowed for every logged-in user, including the trail's author (decision K1).

### `notifications` — stored notifications (REQ-34, REQ-46, REQ-48)

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `id` | `INTEGER GENERATED ALWAYS AS IDENTITY` | no | | PK |
| `user_id` | `INTEGER` | no | | Recipient. FK → `users.id` `ON DELETE CASCADE` |
| `type` | `VARCHAR(32)` | no | | `trail_log` or `storm_alert` |
| `trail_id` | `INTEGER` | yes | `NULL` | FK → `trails.id` `ON DELETE CASCADE` (conventions §5: trail notifications go with the trail) |
| `log_id` | `INTEGER` | yes | `NULL` | FK → `trail_logs.id` `ON DELETE SET NULL` (the notification stays if the log is deleted) |
| `message` | `VARCHAR(500)` | no | | Final text shown to the user |
| `payload` | `JSONB` | no | `'{}'::jsonb` | Extra data for the UI (e.g. `trail_name`, `event_type`, `starts_at`) |
| `event_key` | `VARCHAR(200)` | no | | Idempotency key, see `module-interfaces.md` "Event keys" |
| `is_read` | `BOOLEAN` | no | `false` | |
| `read_at` | `TIMESTAMPTZ` | yes | `NULL` | Set when marked read |
| `created_at` | `TIMESTAMPTZ` | no | `now()` | |

Constraints:

- `uq_notifications_user_event_key`: `UNIQUE (user_id, event_key)`: the same event is stored once per user (REQ-50 at
  the database level; works even if the Redis dedupe key is gone).
- `ck_notifications_type`: `CHECK (type IN ('trail_log','storm_alert'))`
- `ck_notifications_read_state`: `CHECK ((is_read AND read_at IS NOT NULL) OR (NOT is_read AND read_at IS NULL))`

Indexes:

- `ix_notifications_user_unread` on `(user_id, is_read, created_at DESC)`: bell list and unread counter.

> OPEN: Plan rada kept trail notifications after a trail is deleted (`trail_id SET NULL`). `conventions.md` §5 says
> `CASCADE` for "trail notifications", and that file wins, so notifications of a deleted trail are deleted.

> OPEN: no retention limit. Proposal: none for now; the list is paginated.

### `reports` — PDF reports (REQ-56, REQ-63)

| Column | Type | Null | Default | Notes |
|---|---|---|---|---|
| `id` | `INTEGER GENERATED ALWAYS AS IDENTITY` | no | | PK (internal) |
| `job_id` | `VARCHAR(64)` | no | | RQ job id (UUID string); the public identifier in the API |
| `created_by` | `INTEGER` | yes | | Admin who requested it. FK → `users.id` `ON DELETE SET NULL` (conventions §5) |
| `status` | `VARCHAR(16)` | no | `'queued'` | `queued`, `running`, `done`, `failed` |
| `content` | `BYTEA` | yes | `NULL` | The PDF; set only when `done` |
| `error` | `VARCHAR(500)` | yes | `NULL` | Short, non-sensitive reason when `failed` (details in the worker log) |
| `created_at` | `TIMESTAMPTZ` | no | `now()` | |
| `started_at` | `TIMESTAMPTZ` | yes | `NULL` | |
| `finished_at` | `TIMESTAMPTZ` | yes | `NULL` | |
| `expires_at` | `TIMESTAMPTZ` | no | | `created_at + REPORT_TTL_HOURS` (default 24 h) |

Constraints:

- `uq_reports_job_id`: `UNIQUE (job_id)`
- `ck_reports_status`: `CHECK (status IN ('queued','running','done','failed'))`
- `ck_reports_content_when_done`: `CHECK (status <> 'done' OR content IS NOT NULL)`

Indexes:

- `ix_reports_created_by_created_at` on `(created_by, created_at DESC)`: an admin's own reports.
- `ix_reports_expires_at` on `(expires_at)`: purge of expired reports.

Rules: only the admin in `created_by` may read status or download (a report with `created_by = NULL` is no longer
downloadable). The PDF is stored in the database, not on disk, so Engine and worker can run on different computers
(REQ-79). The PDF job has no retry (conventions §6); a failure sets `status = 'failed'`.

> OPEN: Plan rada names the column `requested_by`; `conventions.md` §5 names it `created_by`. Conventions wins.
