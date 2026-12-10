# API: notifications

> **Status: DRAFT (T-0.9).** Owner: C3 Nikola. Blueprint `engine/app/notifications/`. Envelope, errors and pagination
> follow `conventions.md`. Every endpoint requires a valid token (`401 UNAUTHORIZED` otherwise) and works only on the
> caller's own notifications. REQ-34, REQ-46, REQ-48.

Notifications are created only by the server (`create_notification`, `notify_followers`, `module-interfaces.md`); there is
no create endpoint. Real-time delivery: `notification.created` (`websocket-events.md` §5.4).

## Notification object

```json
{
  "id": 9021,
  "type": "storm_alert",
  "trail_id": 42,
  "log_id": null,
  "message": "Storm warning for \"Stara planina – uspon na Midžor\": thunderstorm expected.",
  "payload": { "trail_name": "Stara planina – uspon na Midžor", "event_type": "thunderstorm", "starts_at": "2026-12-11T14:00:00Z" },
  "is_read": false,
  "read_at": null,
  "created_at": "2026-12-10T12:30:00Z"
}
```

`type` ∈ `trail_log`, `storm_alert`. `trail_id` / `log_id` may be `null`. `event_key` is internal and not returned.

Payload by type:

| Type | `payload` keys |
|---|---|
| `trail_log` | `trail_name`, `log_id`, `logged_by` (`{ "id", "first_name", "last_name" }`), `duration_min` |
| `storm_alert` | `trail_name`, `event_type`, `starts_at` (and `ends_at` if C4 provides it) |

## GET `/api/notifications`: my notifications

- Auth: logged in. Paginated, newest first (`created_at DESC, id DESC`).
- Query: `page`, `per_page`, `unread_only` (`true` / `false`, default `false`).
- Response `200`:

```json
{
  "data": [ { "...": "notification object" } ],
  "meta": { "page": 1, "per_page": 20, "total": 12, "pages": 1, "unread_count": 3 }
}
```

`meta.unread_count` is always the total number of unread notifications of the user (not only on this page), so the bell
counter is correct after login (REQ-48).

| Status | Code | When |
|---|---|---|
| 422 | `VALIDATION_ERROR` | Invalid `page`, `per_page` or `unread_only` |

## GET `/api/notifications/unread-count`: bell counter

- Auth: logged in. Response `200`: `{ "data": { "unread_count": 3 } }`.

## PATCH `/api/notifications/{notification_id}/read`: mark one as read

- Auth: logged in, recipient only. Idempotent: marking an already read notification keeps the original `read_at`.
- Request body: none.
- Response `200`: `{ "data": <notification object>, "meta": { "unread_count": 2 } }`.

| Status | Code | When |
|---|---|---|
| 404 | `NOT_FOUND` | Does not exist **or belongs to another user** (404 instead of 403, so ids of others are not revealed) |

## PATCH `/api/notifications/read-all`: mark all as read

- Auth: logged in. Idempotent. Marks every unread notification of the caller that was created up to the moment of the
  request.
- Request body: none.
- Response `200`: `{ "data": { "updated": 3, "unread_count": 0 } }`.

> OPEN: deleting notifications is not in the spec; not offered in this version.
