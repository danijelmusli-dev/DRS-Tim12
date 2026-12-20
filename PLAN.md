# Plan za večeras: KT1 (23.12) + što više projekta

## Context

KT1 = komponente 1–3 iz spec-a: **Client + Engine + Database povezani, u Docker-u** (odgovor korisnika).
Stanje 20.12: u `main`-u su Engine kostur (T-0.3), ugovori C3/C4 (DRAFT) i C3 stub-ovi. React kostur je PR #5 (odobren, nije spojen).
Nema Docker-a, CI-ja, modela, migracija; ugovori C1/C2 ne postoje; `main` nije zaštićen.
Ceo tim je aktivan večeras. Cilj: KT1 zatvoren večeras, pa nastavak po iteracijama dokle se stigne.

Ključna ideja za brzinu i čist git: **cela šema baze odjednom.** Svaki vlasnik u talasu 1 piše samo svoje `models.py`
i svoju sekciju u `db-schema.md`, bez migracije. Posle toga C4 generiše **jednu** početnu migraciju za sve tabele.
Tako nema reda za migracije (P8: jedna glava) u talasima 2–4, jer funkcionalnosti rade nad postojećim tabelama.

## Pravila za večeras (git)

- Jedan task = jedna grana `<ime>/T-x.y-opis` iz svežeg `origin/main`, mali PR, Conventional Commits, bez AI atribucije.
- Pre PR-a: `git fetch && git rebase origin/main`, `--force-with-lease` samo na svoju granu.
- Review parovi: C1↔C2, C3↔C4. **Review u roku od ~15 min** od poruke „PR spreman“ u grupi.
- Merge: **Squash and merge** + brisanje grane (linearna istorija, jedan commit po tasku). Merge-uje autor PR-a posle odobrenja.
- Migracije: samo C4 u talasu 1.5. Svaka kasnija promena šeme = poruka „MIGRATION LOCK T-x.y“ u grupi, jedan po jedan.
- Ugovor se ne menja bez poruke vlasniku (MESSAGES.md). TASKS.md: svako ažurira svoje redove pri svakoj promeni statusa.

## Talas 0 — odmah (C1, ~15 min)

1. **T-0.2** branch protection na `main`: obavezan PR, 1 odobrenje, poništavanje odobrenja posle novog push-a, zabrana force push-a i brisanja. Obavezni CI check-ovi se dodaju kad T-0.5 postoji.
2. Review i merge **PR #5** (T-0.6, Kiki) — C1 je review par; Kiki merge-uje.

## Talas 1 — šema i ugovori (paralelno, ~1–1.5 h)

| Član | Task | Sadržaj |
|---|---|---|
| C1 | **T-0.7** `musli/T-0.7-contracts-identity` | `api/auth.md`, `api/users.md`; `db-schema.md` C1: `users`, `role_requests`, `images`; Redis ključevi `auth:*`; `module-interfaces.md` C1; `users/models.py`, `uploads/models.py`; stub-ovi `login_required`, `role_required`, `verify_socket_token`, `upload_image`, `delete_image`, `enqueue_comment_email`; klijent `features/auth/tokenStorage.ts`. Potvrda C3 pitanja: `upload_image` vraća URL. |
| C2 | **T-0.8** `kiki/T-0.8-contracts-trails` | `api/trails.md`, `api/social.md`; `db-schema.md` C2: `massifs`, `trails`, `trail_sections`, `tags`, `trail_tags`, `ratings`, `comments`, `favorites`; `trails/models.py`, `social/models.py`; stub-ovi `get_top_authors`, `get_author_stats`, `invalidate_trail_caches`. |
| C3 | **T-0.9 završetak** `nikola/T-0.9-models` | `activity/models.py` (`trail_logs`, `follows`), `notifications/models.py`, `reports/models.py` po postojećem `db-schema.md`; uklanja DRAFT kad C1/C2/C4 potvrde. |
| C4 | **T-0.4** `vuk/T-0.4-docker-compose` | 6 servisa (client nginx, engine gunicorn+gevent, postgres, redis, worker, storm-worker; workeri mogu biti „idle“ stub), healthcheck-ovi, volume, `client/Dockerfile`, `nginx.conf`, runtime `config.js`, `.env.example`, engine entrypoint `flask db upgrade` pa gunicorn. |
| C4 | **T-0.12** `vuk/T-0.12-model-registry` (mali, prvi) | `engine/app/models.py` koji importuje sve `*/models.py` (stub fajlovi po P10) + `migrations/env.py` `target_metadata = db.metadata`, da autogenerate vidi sve tabele. Ide PRE modela ostalih (oni samo popune svoj stub). |

Pravila za modele: FK kroz string (`ForeignKey("users.id")`), `ON DELETE` po `conventions.md` §5, enum = `VARCHAR + CHECK`, `TIMESTAMPTZ` UTC (već usvojeno u C3 sekciji). Testovi: unit test da se modeli importuju i da metadata sadrži tabele.

## Talas 1.5 — početna migracija (C4, posle merge-a C1/C2/C3 modela)

**T-0.11** `vuk/T-0.11-initial-schema`: `flask db migrate -m "initial schema"` na svežem `main`-u, ručni pregled (FK redosled, CHECK, indeksi), `flask db upgrade` + `downgrade` na čistom Postgres-u, integracioni test da sve tabele postoje.

**KT1 gotov kada:** `docker compose up --build` → 6 servisa healthy/running; engine sam pokrene migraciju; `\dt` u Postgres-u prikazuje sve tabele; klijent prikazuje odgovor `GET /api/health` (`db: ok`).

## Talas 2 — Iteracija 1 backend (posle T-0.11)

| C1 | C2 | C3 | C4 |
|---|---|---|---|
| T-1.1 registracija → T-1.2 prijava/blokada/odjava/dekoratori → T-1.4 slike | T-1.5 CRUD staze → T-1.6 lista/filteri | T-1.8 WebSocket → T-1.9 obaveštenja | **T-0.5 CI** → T-1.10 prognoza+keš → T-1.12 seed okvir |

C2 i C3 do T-1.2 rade sa stub dekoratorima (mock u testovima); potpis se ne menja kad stigne prava verzija.

## Talas 3 — frontend It. 1 + Iteracija 2

- C1: T-1.3 auth UI, T-2.1 profil, T-2.2 zahtevi za autora, T-2.3 imejl (RQ), T-2.4 admin UI
- C2: T-1.7 UI staza, T-2.5 ocene, T-2.6 komentari, T-2.7 omiljene, T-2.9 invalidacija prognoze, T-2.8 spajanje stranice staze (poslednji)
- C3: T-2.10 dnevnik i rekord, T-2.11 praćenje, T-2.12 UI aktivnosti
- C4: T-1.11 WeatherWidget, T-2.14 RQ worker, T-2.13 circuit breaker

## Talas 4 — Iteracija 3 i 4 (ako ostane vremena)

C2 T-3.1–T-3.3 keševi i popularne · C3 T-3.4–T-3.6 profil autora, statistika, PDF · C4 T-3.7 storm, T-3.8 Redis ključevi, T-3.9 više računara ·
C1 (nema It. 3 taskova): review/bezbednosni pregled tuđih PR-ova + T-4.1 seed korisnika, pa T-4.5 provera pokrivenosti.

## Kritični fajlovi

- `engine/app/models.py` (novi, C4), `engine/migrations/env.py` (C4), `engine/migrations/versions/*` (T-0.11)
- `engine/app/{users,uploads,trails,social,activity,notifications,reports}/models.py`
- `docs/contracts/db-schema.md`, `module-interfaces.md`, `redis-keys.md`, `api/*.md`
- `docker-compose.yml`, `client/Dockerfile`, `client/nginx.conf`, `client/public/config.js`, `.env.example`
- Postojeće za reuse: `app/extensions.py` (`db`, `migrate`), `app/factory.py` (`create_app`, `MIGRATIONS_DIR`), `app/infra/health.py`, `engine/tests/conftest.py` (`integration_app` sa pravim Postgres-om).

## Provera

- Po PR-u: `ruff check`, `ruff format --check`, `mypy`, `pytest` (integracioni sa `TEST_DATABASE_URL`); klijent `npm run lint/typecheck/test/build`.
- KT1: `docker compose down -v && docker compose up --build`, `docker compose ps`, `docker compose exec postgres psql -c '\dt'`, otvoriti klijent i videti health.
- Posle T-0.5: CI zelen na `main`-u, pa C1 dodaje CI check-ove u branch protection.

## Otvoreno

- CI (T-0.5) je po `CLAUDE.md` kod C4. Odluka A9 od 13.12 (CI prelazi na C1) nije primenjena. Plan ostavlja CI kod C4 u talasu 2.
  Ako želiš da ga preuzme C1 (C4 je usko grlo), to je izmena `CLAUDE.md` i `decisions.md`, za koju treba odobrenje tima.
