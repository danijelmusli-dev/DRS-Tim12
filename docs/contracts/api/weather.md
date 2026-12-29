# API: weather

> **Status: IMPLEMENTED (T-1.10).** Owner: C4 Vuk. Blueprint `engine/app/weather/`. Envelope, errors, status codes and
> pagination follow `conventions.md` (§2 – §4); only module-specific details are written here.
> Every endpoint requires `Authorization: Bearer <token>` (`@login_required`, C1). A missing, invalid, expired or
> blacklisted token always gives `401 UNAUTHORIZED` and is not repeated in the tables below.

## GET `/api/trails/{trail_id}/weather`: conditions at the trail's peak (REQ-35 – REQ-44)

- Any logged-in user. The Engine calls Open-Meteo; the client never does (REQ-37).
- Uses the trail's peak coordinates (`trails.peak_lat`, `trails.peak_lon`, read-only, C2) and `get_weather` (C4,
  `module-interfaces.md`).
- **The weather API never causes a 5xx** (REQ-44): API errors, timeouts, an open circuit breaker and Redis errors all
  give `200` with `status` `stale` or `unavailable`.

Response `200`:

```json
{
  "data": {
    "trail_id": 42,
    "status": "ok",
    "fetched_at": "2026-12-11T13:05:00Z",
    "current": {
      "temperature_c": -4.2,
      "wind_speed_kmh": 38.5,
      "precipitation_mm": 0.4,
      "visibility_m": 1800,
      "weather_code": 71
    },
    "daily": [
      { "date": "2026-12-12", "temperature_max_c": -1.0, "temperature_min_c": -8.3, "precipitation_sum_mm": 6.2, "wind_speed_max_kmh": 52.0, "weather_code": 73 },
      { "date": "2026-12-13", "temperature_max_c": 0.5, "temperature_min_c": -6.0, "precipitation_sum_mm": 0.0, "wind_speed_max_kmh": 24.1, "weather_code": 3 },
      { "date": "2026-12-14", "temperature_max_c": 2.1, "temperature_min_c": -4.4, "precipitation_sum_mm": 1.1, "wind_speed_max_kmh": 30.7, "weather_code": 61 }
    ]
  }
}
```

| `status` | Meaning | `current` / `daily` | UI text (C4 widget) |
|---|---|---|---|
| `ok` | Fresh data (cache younger than 30 min or a new API call) | filled | – |
| `stale` | API unavailable or breaker open; backup copy (up to 6 h old) | filled, `fetched_at` shows the age | "Podaci možda nisu aktuelni" |
| `unavailable` | API unavailable and no backup | `null` / `[]`, `fetched_at` `null` | "Prognoza trenutno nije dostupna" |

- Units: °C, km/h, mm, m. `weather_code` is the WMO code from Open-Meteo; the client maps it to an icon and text.
- `current.visibility_m` may be `null` when the weather model gives no visibility for that point.
- `daily` = the next three calendar days after today (Europe/Belgrade); today is covered by `current`.

| Status | Code | When |
|---|---|---|
| 404 | `NOT_FOUND` | Trail does not exist |

> OPEN: "naredna tri dana" (REQ-35) read as tomorrow + 2 days. If the team prefers today + 2 days, only the slice changes.
