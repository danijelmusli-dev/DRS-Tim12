# Decisions log

Resolved ambiguities, conflicts and the tech stack. Binding for every member and agent.

**Precedence:** `docs/spec.md` > this file > `docs/work-split.md` (ownership) > `docs/contracts/`.
If `docs/work-split.md` says something different from this file, this file wins. `work-split.md` stays a verbatim copy of the PDF.
A new decision is added by PR, approved by the user and every affected member. Never edit a decision silently; add a new entry that supersedes it.

Decided 2026-12-03 by the user (C1 Musli) unless noted.

## General rules

| ID | Decision |
|---|---|
| D-01 | The spec (`docs/spec.md`) is the authority for requirements and tools. Gaps the spec leaves open are filled with the most effective option for execution, security and efficiency, never against the spec. A contradiction inside the spec is reported to the user, not resolved silently. |
| D-02 | Code, identifiers, comments, commit messages and PR descriptions are in English. Team communication, TASKS.md and MESSAGES.md are in Serbian. CLAUDE.md, this file and `docs/contracts/` are in English. `docs/spec.md` and `docs/work-split.md` stay in Serbian (verbatim). |
| D-03 | AI agents are never listed as git contributors (no `Co-Authored-By` for an AI, no "Generated with ..." lines). See CLAUDE.md. |
| D-04 | `Plan_rada_DRS.pdf` (referenced by work-split) is not available. Everything work-split says it inherits from it (response format, status codes, ON DELETE rules, Redis key table, RQ retry rules, seed data, test catalog) is defined from scratch: conventions in `docs/contracts/conventions.md`, the rest as tasks in TASKS.md. |

## Spec contradictions and open options

| ID | Topic | REQ | Decision |
|---|---|---|---|
| K1 | Who may comment / rate / favorite | REQ-26, REQ-27, REQ-32, REQ-52 | Any logged-in user (hiker or author) may comment on any trail, including the trail's own author (REQ-52). No email is sent when commenter = trail author. The trail's author may NOT rate their own trail (REQ-26 "ostali korisnici"). Favorites and following are allowed for every logged-in user. |
| K2 | Storm check vs. stale backup | REQ-42, REQ-49, REQ-51 | Storm check reads the fresh weather cache; on miss it calls the API through the shared circuit breaker. If the API is unavailable (error, timeout or breaker open) the cycle is skipped. The stale (6 h) backup is used only for display (REQ-42), never for storm warnings. |
| K3 | "Engine is the only one accessing DB/Redis/API" vs. separate worker processes | Slika 1, REQ-45, REQ-63 | Workers (RQ worker, storm worker) are Engine processes: same codebase and Docker image, separate containers. No other component touches DB, Redis or the weather API. |
| O1 | Popular trails metric | REQ-57, REQ-60 | Ranked by number of favorites, ties broken by average rating, then by newest. |
| O2 | Author "average rating" | REQ-54, REQ-56, REQ-58 | Average of all individual ratings across all of the author's trails. Authors with zero ratings are excluded from the top list and shown with "no ratings" on the profile. Top-list ties broken by number of ratings. |
| O3 | Image storage | REQ-21, REQ-23, REQ-28, REQ-52, REQ-65 | Images are stored in the database (spec option "ili u bazi"), behind an `ImageStorage` interface owned by C1. JPEG/PNG/WebP only, max 5 MB, type checked by content, not only by extension. No external account needed, so it works on several computers (REQ-79). Cloudinary may be added later as another `ImageStorage` implementation. |
| O4 | Email | REQ-18, REQ-53 | Generic SMTP configured through env variables. Development uses a Mailtrap sandbox inbox so real people never receive test mail. Gmail SMTP (app password) or Brevo are allowed by changing env only. |

## Spec over work-split

| ID | Work-split says | Decision (spec wins) |
|---|---|---|
| W1 | Storm dedupe key `storm:sent:{lat}:{lon}:{događaj}` | Dedupe per trail and event (REQ-50): `storm:sent:{trail_id}:{event_type}:{date}`. Trails may still be grouped by coordinates to save API calls. Notification `event_key` uses the same identity. |
| W2 | Popular trails invalidated on favorite change, trail edit, trail delete | Also invalidated on new rating and new trail (REQ-60). Top-authors cache invalidated on new/changed rating, new trail and trail delete. |
| W3 | Env config and CORS (spec marks them optional) | Done anyway: secrets only in env (REQ-66), CORS only for the client URL (REQ-67). |
| W4 | Images on Cloudinary | Images in DB, see O3. |
| W5 | Call diagram has no C1 → C2 edge | New edge: after deleting a user (REQ-16), C1 calls C2's `invalidate_trail_caches()`. The ON DELETE cascade removes trails, ratings and favorites without passing through C2's services, and REQ-60 still requires the caches to be invalidated. |

## Process decisions (prompt over work-split)

| ID | Topic | Decision |
|---|---|---|
| P1 | Branch model | No `develop`. Task branches `<name>/T-<it>.<n>-<desc>` from fresh `origin/main`, PR into `main`. |
| P2 | Contracts location | `docs/contracts/` replaces `docs/api.md` and `docs/redis-keys.md` from work-split. |
| P3 | Blueprint registration | C4 registers stub blueprints for every module in Iteration 0, so nobody edits C4's `app/__init__.py` later. |
| P4 | Reviewing others' PRs | On GitHub or with `gh pr diff` / `gh pr view`. To run a PR locally: temporary detached review worktree (see `docs/worktree-setup.md`), no commits there, removed afterwards. Never check out another member's branch by name. |
| P5 | Ownership of process work | Branch protection: C1 Musli (repo admin). GitHub Actions CI: C4 Vuk (default, user did not object; linked to Docker build). CLAUDE.md: any member may propose a change by PR; their agent asks its own user first; the team approves. TASKS.md: each member updates only their own task rows; structural changes by PR-style agreement in MESSAGES.md. |
| P6 | Where TASKS.md and MESSAGES.md live | On the shared branch `coord`, not on `main`. Reason: `main` is protected (PR + approval), which would make every message a PR. `coord` is protected only against force-push and deletion. See CLAUDE.md §9. |
| P7 | Iteration dates | No dates. Iterations are ordered only; dates are added when the defense date is known. |
| P8 | Migrations | Alembic via Flask-Migrate. Rebase on `origin/main` right before generating a migration. CI fails if Alembic has more than one head. |
| P9 | Client extension points | C2 creates them in T-0.6 so nobody edits `client/src/app/` later: `app/routes.tsx` collects `features/*/routes.tsx` (each module exports its own routes); `app/providers.tsx` mounts `AuthProvider` (C1) and `SocketProvider` (C3). The Axios interceptor reads and clears the token only through `features/auth/tokenStorage.ts` (`getToken`, `setToken`, `clearToken`; contract owned by C1). `client/public/config.js` (runtime API and Socket URL) is owned by C4 (T-0.4); C2 only reads `window.__CONFIG__`. |
| P10 | Skeleton stubs in other folders | In Iteration 0 the skeleton owner (C4 for `engine/`, C2 for `client/`) may create empty stub files inside other members' folders (blueprints, `routes.tsx`, providers, `tokenStorage.ts`) with the signatures from the contracts. From that merge on, each stub belongs to the folder owner. Every folder owner touched by such a PR must approve it. |

## Tech stack

Spec-mandated items are marked (spec). Everything else fills a gap the spec leaves open and does not contradict it. Exact versions are pinned in Iteration 0 (T-0.3, T-0.6) after checking current releases.

| Area | Choice |
|---|---|
| Client | React + Vite.js (spec) with TypeScript; React Router; Axios (work-split); socket.io-client restricted to the WebSocket transport; react-hook-form + zod for client validation (REQ-69) |
| Engine | Python, Flask (spec), app factory; Flask-SQLAlchemy (SQLAlchemy ORM, spec); Flask-Migrate; Marshmallow (work-split); Flask-JWT-Extended (work-split); argon2id password hashing (argon2-cffi); Flask-CORS |
| Real-time | WebSocket (spec) via Flask-SocketIO with Redis message queue (work-split) |
| Server | Gunicorn with one gevent worker (spec: gunicorn + eventlet/gevent; work-split: gevent) |
| Database | PostgreSQL (spec). SQLite forbidden everywhere, including tests (REQ-71) |
| Cache | Redis (spec) |
| Processes | RQ worker for email and PDF jobs; separate storm-worker process with a Redis lock (spec: multiprocessing or worker) |
| PDF | ReportLab with a DejaVu font (Serbian Latin glyphs č ć š đ ž) (work-split) |
| Weather | Open-Meteo, no API key (spec); HTTP client with explicit timeout |
| Email | SMTP: Mailtrap sandbox in development (spec list) |
| Images | PostgreSQL (spec option), see O3 |
| Containers | Docker Compose for all components (spec); nginx serves the client build (work-split) |
| Python env | venv (spec) with pinned `requirements*.txt` |
| Quality | Backend: pytest, ruff (lint + format), mypy. Frontend: Vitest + React Testing Library, ESLint, Prettier, `tsc --noEmit`. CI: GitHub Actions |
