# Engine (Flask)

Owner of the skeleton: C4 Vuk. Each module (`app/<module>/`) belongs to its owner (`CLAUDE.md`, "Team").
Running everything in Docker comes with T-0.4; this page is for local development and tests.

## Setup (once)

Python **3.12** (`requires-python` in `pyproject.toml`).

```sh
cd engine
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1    Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

Copy `../.env.example` to `../.env` and fill in the empty values (PostgreSQL, Redis, JWT secret, client URL).

## Run

```sh
flask --app app.factory:create_app run --port 5000
```

`flask run` reads `../.env` by itself (python-dotenv). Keep `SOCKETIO_ASYNC_MODE=threading` there for local runs.

Production (Docker, T-0.4): `gunicorn -k geventwebsocket.gunicorn.workers.GeventWebSocketWorker -w 1 -b 0.0.0.0:5000 wsgi:app`.

## Checks (all must pass before a PR, CLAUDE.md §10)

```sh
ruff check .
ruff format --check .
mypy
pytest
```

Integration tests (`@pytest.mark.integration`) need a real PostgreSQL and Redis. Set `TEST_DATABASE_URL` and
`TEST_REDIS_URL` (a separate Redis database, e.g. `/15`: the tests empty it); without them those tests are skipped
locally and fail in CI. SQLite is never used (REQ-71).

## Where things are

| Path | What |
|---|---|
| `app/factory.py` | `create_app()`: settings, extensions, error handlers, blueprints |
| `app/config.py` | every environment variable, validated at start |
| `app/extensions.py` | `db`, `migrate`, `jwt`, `socketio`, `cors` |
| `app/blueprints.py` | the list of module blueprints (all under `/api`) |
| `app/models.py` | model registry: finds and imports every `app/<module>/models.py`, so Alembic sees all tables (T-0.12) |
| `app/common/` | `success`, `created`, `success_list`, `no_content`; `ApiError` subclasses; `parse_page_params`, `parse_sort`, `paginate` |
| `app/infra/` | `get_redis()`, `get_queue()`, `GET /api/health` |
| `app/<module>/routes.py` | the module's `bp`; routes are added by the owner |
| `migrations/` | Alembic (Flask-Migrate): `flask --app app.factory:create_app db migrate -m "..."` after rebasing on `origin/main` (CLAUDE.md §5) |

Writing a route:

```python
from flask import request

from app.common.errors import NotFound
from app.common.pagination import paginate, parse_page_params
from app.common.responses import success, success_list


@bp.get("/trails/<int:trail_id>")
def get_trail(trail_id: int):
    trail = services.get_trail(trail_id)  # logic and DB access live in services.py
    if trail is None:
        raise NotFound()
    return success(TrailSchema().dump(trail))
```

A Marshmallow `ValidationError` raised anywhere becomes `422 VALIDATION_ERROR` with `details`; Redis or database
outages become `503 SERVICE_UNAVAILABLE`; anything unexpected becomes a generic `500` and is logged.
