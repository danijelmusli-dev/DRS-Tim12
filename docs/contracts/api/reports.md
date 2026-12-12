# API: admin statistics and PDF reports

> **Status: DRAFT (T-0.9).** Owner: C3 Nikola. Blueprint `engine/app/reports/`. Envelope, errors and status codes follow
> `conventions.md`. Every endpoint requires a valid token and the role `admin` (`@role_required("admin")`, C1):
> `401 UNAUTHORIZED` without a valid token, `403 FORBIDDEN` for a non-admin. These two are not repeated below.
> REQ-55, REQ-56, REQ-63.

## GET `/api/admin/statistics`: platform totals (REQ-55)

- Computed on every request from the database (no cache; cheap `COUNT` queries).
- Response `200`:

```json
{
  "data": {
    "users": { "total": 9, "hikers": 5, "authors": 3, "admins": 1 },
    "total_users": 8,
    "total_trails": 14,
    "generated_at": "2026-12-10T13:00:00Z"
  }
}
```

- `total_users` = hikers + authors, as the spec defines it ("ukupan broj korisnika (autora i planinara)").
  `users` gives the count per role, including admins, and `users.total` counts every account.

> OPEN: whether admins should count in `total_users`. The spec names only authors and hikers, so they are excluded;
> the per-role breakdown shows them separately.

## POST `/api/admin/reports`: request a PDF report (REQ-56, REQ-63)

- Creates a `reports` row (`status = queued`) and enqueues the RQ job `reports.tasks.generate_report(report_id)`
  (`get_queue()`, C4; job timeout 180 s, no retry, conventions §6). The HTTP request does not wait for the PDF.
- Request body: none.
- Response `202`:

```json
{
  "data": {
    "job_id": "5b0f6a1e-2c7d-4b1e-9a51-0f3c2d9e8a10",
    "status": "queued",
    "created_at": "2026-12-10T13:00:00Z",
    "expires_at": "2026-12-11T13:00:00Z"
  }
}
```

Report content (built in the worker when the job runs):

1. Top 5 authors by average rating: `get_top_authors(5)` (C2; order and ties per decision O2).
2. The most visited massif: the massif with the most traversal logs. A tie lists every tied massif in alphabetical order.
3. The total number of traversal logs.

Empty data never fails the job: each section shows a message instead (e.g. "No rated authors yet.",
"No traversals logged yet."), and the total is `0`. Text uses DejaVu Sans, which has the glyphs č ć š đ ž.

| Status | Code | When |
|---|---|---|
| 409 | `CONFLICT` | The admin already has a report in `queued` or `running` |
| 503 | `SERVICE_UNAVAILABLE` | Queue (Redis) unavailable; the report row is marked `failed` |

> OPEN: one active report per admin (409) is a choice to stop repeated clicks from filling the queue.

> OPEN: the most visited massif when tied. Proposal: list all tied massifs (honest data) rather than picking one.

> RESOLVED (C4, T-0.10): Redis down → `503 SERVICE_UNAVAILABLE`. The code is added to `conventions.md` §3 once PR #1
> (T-0.1) is merged.

## GET `/api/admin/reports`: my reports

- Lists the caller's reports that have not expired, newest first. Paginated.
- Response `200`: `{ "data": [ <report status object> ], "meta": { ... } }`.

## GET `/api/admin/reports/{job_id}`: report status

- Only the admin who requested it (`created_by`).
- Response `200` (report status object):

```json
{
  "data": {
    "job_id": "5b0f6a1e-2c7d-4b1e-9a51-0f3c2d9e8a10",
    "status": "done",
    "error": null,
    "created_at": "2026-12-10T13:00:00Z",
    "finished_at": "2026-12-10T13:00:04Z",
    "expires_at": "2026-12-11T13:00:00Z",
    "download_url": "/api/admin/reports/5b0f6a1e-2c7d-4b1e-9a51-0f3c2d9e8a10/download"
  }
}
```

`status` ∈ `queued`, `running`, `done`, `failed`. `download_url` is `null` unless `done`; `error` is a short generic
reason only when `failed`.

| Status | Code | When |
|---|---|---|
| 403 | `FORBIDDEN` | Another admin's report |
| 404 | `NOT_FOUND` | Unknown `job_id` or the report has expired |

## GET `/api/admin/reports/{job_id}/download`: download the PDF

- Only the admin who requested it. Response `200` with `Content-Type: application/pdf`,
  `Content-Disposition: attachment; filename="report-YYYY-MM-DD.pdf"`, `Cache-Control: no-store`; body = PDF bytes
  (not the JSON envelope, conventions §1).

| Status | Code | When |
|---|---|---|
| 403 | `FORBIDDEN` | Another admin's report |
| 404 | `NOT_FOUND` | Unknown `job_id` or expired |
| 409 | `CONFLICT` | Report not ready (`queued`, `running`) or `failed` |

Expired reports (`expires_at < now()`) are treated as missing and are deleted by `purge_expired_reports()`
(see `module-interfaces.md`, C3, OPEN on who calls it).
