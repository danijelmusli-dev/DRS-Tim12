"""Pure rules for the trail record (REQ-31) and a user's highest summit (REQ-54).

Both values are derived from traversal logs every time, never stored, so editing or deleting a log changes them
immediately (work-split C3: "računa se iz zapisa").
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class TrailLog:
    id: int
    user_id: int
    trail_id: int
    traversed_on: date
    duration_min: int


@dataclass(frozen=True, slots=True)
class Summit:
    trail_id: int
    elevation_m: int
    first_log_id: int


def _record_sort_key(log: TrailLog) -> tuple[int, date, int]:
    # Fastest first; tie -> earlier date; tie -> smaller id (stable and deterministic).
    return (log.duration_min, log.traversed_on, log.id)


def trail_record(logs: Iterable[TrailLog], trail_id: int) -> TrailLog | None:
    """Return the fastest traversal of ``trail_id`` among ALL users, or ``None`` if the trail has no logs."""
    candidates = [log for log in logs if log.trail_id == trail_id]
    return min(candidates, key=_record_sort_key, default=None)


def highest_summit(
    logs: Iterable[TrailLog],
    user_id: int,
    peak_elevation_by_trail: Mapping[int, int],
) -> Summit | None:
    """Return the highest peak among trails in ``user_id``'s own log, or ``None`` if the user has no logs.

    Tie on elevation -> the trail that the user logged first (earlier date, then smaller log id).
    Logs of trails missing from ``peak_elevation_by_trail`` (deleted trail) are ignored.
    """
    best: tuple[int, date, int, int] | None = None  # (-elevation, date, log_id, trail_id)
    for log in logs:
        if log.user_id != user_id or log.trail_id not in peak_elevation_by_trail:
            continue
        candidate = (-peak_elevation_by_trail[log.trail_id], log.traversed_on, log.id, log.trail_id)
        if best is None or candidate < best:
            best = candidate
    if best is None:
        return None
    neg_elevation, _, log_id, trail_id = best
    return Summit(trail_id=trail_id, elevation_m=-neg_elevation, first_log_id=log_id)
