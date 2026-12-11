from dataclasses import replace
from datetime import date

from record import Summit, TrailLog, highest_summit, trail_record

TRAIL_A, TRAIL_B, TRAIL_C = 1, 2, 3
ALICE, BOB = 10, 20
PEAKS = {TRAIL_A: 1500, TRAIL_B: 2017, TRAIL_C: 2017}


def log(id_: int, user: int, trail: int, day: int, minutes: int) -> TrailLog:
    return TrailLog(id=id_, user_id=user, trail_id=trail, traversed_on=date(2026, 11, day), duration_min=minutes)


# ---------- trail record ----------


def test_record_empty_log_is_none():
    assert trail_record([], TRAIL_A) is None


def test_record_trail_without_own_logs_is_none():
    assert trail_record([log(1, ALICE, TRAIL_B, 1, 100)], TRAIL_A) is None


def test_record_is_fastest_among_all_users():
    logs = [log(1, ALICE, TRAIL_A, 1, 240), log(2, BOB, TRAIL_A, 2, 180), log(3, ALICE, TRAIL_A, 3, 200)]
    assert trail_record(logs, TRAIL_A).id == 2


def test_record_tie_earlier_date_wins():
    logs = [log(1, ALICE, TRAIL_A, 5, 180), log(2, BOB, TRAIL_A, 3, 180)]
    assert trail_record(logs, TRAIL_A).id == 2


def test_record_tie_same_date_smaller_id_wins():
    logs = [log(7, ALICE, TRAIL_A, 3, 180), log(4, BOB, TRAIL_A, 3, 180)]
    assert trail_record(logs, TRAIL_A).id == 4


def test_record_ignores_other_trails():
    logs = [log(1, ALICE, TRAIL_B, 1, 10), log(2, BOB, TRAIL_A, 1, 300)]
    assert trail_record(logs, TRAIL_A).id == 2


def test_record_changes_when_record_log_is_edited_slower():
    logs = [log(1, ALICE, TRAIL_A, 1, 150), log(2, BOB, TRAIL_A, 2, 180)]
    assert trail_record(logs, TRAIL_A).id == 1
    edited = [replace(logs[0], duration_min=200), logs[1]]
    assert trail_record(edited, TRAIL_A).id == 2


def test_record_changes_when_other_log_is_edited_faster():
    logs = [log(1, ALICE, TRAIL_A, 1, 150), log(2, BOB, TRAIL_A, 2, 180)]
    edited = [logs[0], replace(logs[1], duration_min=120)]
    assert trail_record(edited, TRAIL_A).id == 2


def test_record_after_deleting_record_log_falls_back_to_next():
    logs = [log(1, ALICE, TRAIL_A, 1, 150), log(2, BOB, TRAIL_A, 2, 180), log(3, BOB, TRAIL_A, 3, 190)]
    remaining = [entry for entry in logs if entry.id != 1]
    assert trail_record(remaining, TRAIL_A).id == 2


def test_record_after_deleting_only_log_is_none():
    logs = [log(1, ALICE, TRAIL_A, 1, 150)]
    assert trail_record([entry for entry in logs if entry.id != 1], TRAIL_A) is None


# ---------- highest summit ----------


def test_summit_empty_log_is_none():
    assert highest_summit([], ALICE, PEAKS) is None


def test_summit_user_without_logs_is_none():
    assert highest_summit([log(1, BOB, TRAIL_B, 1, 100)], ALICE, PEAKS) is None


def test_summit_only_counts_own_logs():
    logs = [log(1, ALICE, TRAIL_A, 1, 100), log(2, BOB, TRAIL_B, 1, 100)]
    assert highest_summit(logs, ALICE, PEAKS) == Summit(trail_id=TRAIL_A, elevation_m=1500, first_log_id=1)


def test_summit_is_highest_elevation():
    logs = [log(1, ALICE, TRAIL_A, 1, 100), log(2, ALICE, TRAIL_B, 2, 100)]
    assert highest_summit(logs, ALICE, PEAKS).trail_id == TRAIL_B


def test_summit_tie_on_elevation_first_logged_wins():
    logs = [log(5, ALICE, TRAIL_C, 2, 100), log(6, ALICE, TRAIL_B, 4, 100)]
    assert highest_summit(logs, ALICE, PEAKS).trail_id == TRAIL_C


def test_summit_tie_same_date_smaller_log_id_wins():
    logs = [log(9, ALICE, TRAIL_C, 2, 100), log(6, ALICE, TRAIL_B, 2, 100)]
    assert highest_summit(logs, ALICE, PEAKS) == Summit(trail_id=TRAIL_B, elevation_m=2017, first_log_id=6)


def test_summit_repeated_trail_reports_first_log():
    logs = [log(3, ALICE, TRAIL_B, 9, 100), log(2, ALICE, TRAIL_B, 1, 100)]
    assert highest_summit(logs, ALICE, PEAKS).first_log_id == 2


def test_summit_after_editing_log_to_other_trail():
    logs = [log(1, ALICE, TRAIL_A, 1, 100), log(2, ALICE, TRAIL_B, 2, 100)]
    edited = [logs[0], replace(logs[1], trail_id=TRAIL_A)]
    assert highest_summit(edited, ALICE, PEAKS).trail_id == TRAIL_A


def test_summit_after_deleting_highest_log():
    logs = [log(1, ALICE, TRAIL_A, 1, 100), log(2, ALICE, TRAIL_B, 2, 100)]
    assert highest_summit([logs[0]], ALICE, PEAKS).trail_id == TRAIL_A


def test_summit_after_deleting_all_logs_is_none():
    assert highest_summit([], ALICE, PEAKS) is None


def test_summit_ignores_logs_of_unknown_trail():
    logs = [log(1, ALICE, 999, 1, 100), log(2, ALICE, TRAIL_A, 2, 100)]
    assert highest_summit(logs, ALICE, PEAKS).trail_id == TRAIL_A
