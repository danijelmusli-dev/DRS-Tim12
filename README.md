# DRS-Tim12: hiking trails platform

React client, Flask Engine, PostgreSQL and Redis, all in Docker. Team rules: `CLAUDE.md`; onboarding: `docs/onboarding.md`;
requirements: `docs/spec.md`; contracts between modules: `docs/contracts/`.

## Run everything (Docker)

Needs Docker Desktop (or Docker Engine with Compose v2).

```sh
cp .env.example .env        # Windows PowerShell: Copy-Item .env.example .env
```

Fill in the empty values in `.env`:

| Variable | Value |
|---|---|
| `POSTGRES_PASSWORD` | any password, letters and digits only |
| `JWT_SECRET_KEY` | `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `CORS_ORIGINS` | `http://localhost:8080` (the client's address) |

`DATABASE_URL` and `REDIS_URL` may stay empty: Docker Compose sets them for the containers.

```sh
docker compose up --build
```

| Container | What | Address |
|---|---|---|
| `client` | nginx with the built React app | http://localhost:8080 |
| `engine` | Flask API + Socket.IO (Gunicorn, one gevent worker); runs `flask db upgrade` at start | http://localhost:5000/api/health |
| `postgres` | PostgreSQL 16, data in the `postgres-data` volume | not published |
| `redis` | Redis 7: cache, circuit breaker, job queue, Socket.IO message queue | not published |
| `worker` | RQ worker (emails, PDF reports) | – |
| `storm-worker` | periodic storm check (stub until T-3.7) | – |

`docker compose ps` shows the state (`healthy` / `running`). Useful commands:

```sh
docker compose logs -f engine                     # follow one container's log
docker compose exec postgres psql -U drs -d drs   # SQL shell (\dt lists the tables)
docker compose down                               # stop (data stays)
docker compose down -v                            # stop and delete the database and Redis data
```

`POSTGRES_PASSWORD` is set only when the database volume is created. After changing it, run `docker compose down -v`
(this deletes the data) or the engine cannot log in to PostgreSQL.

## Several computers (REQ-79)

On the computer that runs Docker, find its IP address in the local network (e.g. `192.168.1.10`) and set in `.env`:

```sh
CLIENT_API_URL=http://192.168.1.10:5000/api
CLIENT_SOCKET_URL=http://192.168.1.10:5000
CORS_ORIGINS=http://192.168.1.10:8080
```

Restart with `docker compose up -d`; no rebuild is needed, the client container writes `config.js` from these values at
start. Other computers open `http://192.168.1.10:8080`. Allow ports 8080 and 5000 in the firewall of the Docker computer.

## Develop without Docker

Engine: `engine/README.md` (venv, tests, migrations). Client: `client/README.md` (`npm run dev`).

## CI

Every pull request into `main` runs `.github/workflows/ci.yml` and `attribution.yml` (GitHub Actions). All four jobs must be green before a
merge; they are the required checks of the branch protection:

| Job | What it checks |
|---|---|
| `backend` | `ruff check`, `ruff format --check`, `mypy`, `pytest` with real PostgreSQL 16 and Redis 7 (one Alembic head, no drift between models and migrations) |
| `client` | ESLint, Prettier, `tsc --noEmit`, Vitest, `vite build` |
| `docker` | `docker compose build`, all services up and healthy, `/api/health`, migrations applied, client and `config.js` served |
| `attribution` | separate workflow `attribution.yml`, also on edits of the PR text: no AI credited in any commit (message, author, committer) or in the PR title and description (CLAUDE.md §8, same rules as `.githooks/commit-msg`) |

