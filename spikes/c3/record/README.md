# Spike: trail record and highest summit (NOT FOR MERGE)

Pure functions in `record.py`, no database:

- `trail_record(logs, trail_id)`: fastest traversal among **all** users; tie → earlier date → smaller id; no logs → `None` (REQ-31).
- `highest_summit(logs, user_id, peak_elevation_by_trail)`: highest peak among trails in the user's **own** log; tie on
  elevation → the trail logged first (earlier date → smaller log id); no logs → `None` (REQ-54).

Edit and delete are tested by recomputing on a changed list: the values are derived, never stored.
In the real module the same rules become SQL (`ORDER BY duration_min, traversed_on, id LIMIT 1`, index
`ix_trail_logs_trail_record`, see `docs/contracts/db-schema.md`).

```bash
cd spikes/c3/record
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m pytest -v
```
