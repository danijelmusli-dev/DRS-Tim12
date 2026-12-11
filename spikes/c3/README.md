# C3 spikes (Nikola): real-time, PDF, record

> **NOT FOR MERGE.** Throw-away experiments that de-risk C3's module before implementation (T-0.9). Nothing here is
> production code, nothing here is imported by `engine/` or `client/`. Findings go into `docs/contracts/` and into the
> real modules; this branch (`nikola/spike-c3-realtime-pdf`) is deleted afterwards.

| Spike | Question it answers | Needs |
|---|---|---|
| [`socketio-mq/`](socketio-mq/README.md) | Does Flask-SocketIO under Gunicorn + gevent deliver an event emitted by a *separate* process through the Redis message queue to room `user:{id}` only, over WebSocket only? | Docker (Redis + the Gunicorn server; Gunicorn does not run on Windows) |
| [`pdf-report/`](pdf-report/README.md) | Can ReportLab + DejaVu Sans build the admin report with Serbian Latin letters (č ć š đ ž), and handle empty data? | Python only (the font is downloaded by a script) |
| [`record/`](record/README.md) | Pure rules for the trail record and a user's highest summit (ties, empty log, edit, delete) | Python only |

Each spike has its own `.venv`, a `requirements.txt` with pinned versions and its own pytest tests.
Commands are in each spike's README. Python 3.13 was used on Windows 11 (Git Bash paths shown; on Linux/macOS use
`.venv/bin/` instead of `.venv/Scripts/`).
