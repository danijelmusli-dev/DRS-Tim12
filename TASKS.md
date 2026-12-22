# TASKS — DRS-Tim12

> Fajl živi na grani `coord` (CLAUDE.md §9). Čitanje: `git fetch origin && git show origin/coord:TASKS.md`.
> Svaki član menja samo **status** svojih taskova (todo / in-progress / review / done), jedan commit po promeni:
> `docs(coord): T-x.y <status>` (`docs/worktree-setup.md` §3).
> Nov task ili izmena tuđeg taska: prvo poruka u MESSAGES.md, pa dogovor.
> Zahtevi: `docs/spec.md` (REQ-xx). Odluke: `docs/decisions.md`. Vlasništvo: `docs/work-split.md`.
> Iteracije nemaju datume (odluka P7).

## Celine (moduli) i vlasnici

| Celina | Vlasnik | Backend (`engine/app/`) | Klijent (`client/src/`) | Deljeni deo |
|---|---|---|---|---|
| Identitet i administracija | C1 Musli | `auth/`, `users/`, `email/`, `uploads/` | `features/auth`, `profile`, `admin-users` | imejl, čuvanje slika, branch protection |
| Staze i interakcije | C2 Kiki | `trails/`, `social/` | `app/`, `shared/`, `features/trails`, `social` | React kostur |
| Aktivnost, obaveštenja, izveštaji | C3 Nikola | `activity/`, `notifications/`, `realtime/`, `reports/` | `features/activity`, `notifications`, `author`, `reports`, `realtime/` | WebSocket |
| Platforma i vremenska prognoza | C4 Vuk | `weather/`, `common/`, `infra/`, app factory, `engine/workers/` | `features/weather` | Docker, Redis, RQ, CI, više računara |

Format taska: **ID · naziv** — vlasnik, grana, status, REQ, opis, zavisnosti, kriterijumi prihvatanja (proverljivi testom).

---

## Iteracija 0 — kostur repoa, CI, Docker, ugovori

**Cilj:** repo sa pravilima, kosturom Engine-a i klijenta, svim kontejnerima, CI-jem i zaštitom `main`-a; ugovori i stub-ovi svih deljenih interfejsa.
**Demo:** `docker compose up --build` podiže 6 kontejnera; klijent prikazuje odgovor `GET /api/health`; PR bez zelenog CI-ja ne može da se merge-uje; svaki interfejs iz `module-interfaces.md` može da se pozove (stub).
**Prihvatanje iteracije:** svi T-0.x su `done`; CI zelen na `main`; `docs/contracts/` popunjen za sve module.

### T-0.1 · Pravila rada i dokumentacija
- **Vlasnik:** C1 Musli · **Grana:** `musli/T-0.1-bootstrap-docs` · **Status:** done
- **REQ:** — (proces)
- **Opis:** `CLAUDE.md`, `CLAUDE.local.md.example`, `docs/spec.md`, `docs/work-split.md`, `docs/decisions.md`, `docs/worktree-setup.md`, `docs/onboarding.md`, nacrt `docs/contracts/conventions.md`, `.gitignore`, `.gitattributes`, `.githooks/commit-msg`, `.claude/settings.json` idu PR-om sa ove grane u `main`. Posle merge-a C1 pravi granu `coord` iz `main`-a i na nju dodaje `TASKS.md` i `MESSAGES.md` (ta dva fajla nikad ne idu u `main`).
- **Zavisnosti:** blokira sve ostale taskove.
- **Prihvatanje:**
  - `.gitignore` sadrži `.env`, `CLAUDE.local.md`, `.claude/settings.local.json`.
  - `sh .githooks/commit-msg` vraća 1 za poruku sa `Co-Authored-By: Claude ...` i 0 za običnu poruku.
  - `git show origin/coord:TASKS.md` i `git show origin/coord:MESSAGES.md` rade.

### T-0.2 · Branch protection za `main` i `coord`
- **Vlasnik:** C1 Musli · **Grana:** — (podešavanje na GitHub-u) · **Status:** done (`main` zaštićen 2026-12-20; CI check-ovi se dodaju posle T-0.5)
- **REQ:** — (proces)
- **Opis:** `main`: obavezan PR, najmanje 1 odobrenje, poništavanje odobrenja posle novog push-a, obavezni CI check-ovi iz T-0.5, zabranjen force push i brisanje. `coord`: zabranjen force push i brisanje, bez obaveznog PR-a.
- **Zavisnosti:** blokiran od T-0.1; za obavezne check-ove blokiran od T-0.5 (prvo se uključi PR + odobrenje, check-ovi se dodaju kad CI postoji).
- **Prihvatanje:**
  - `git push origin main` sa lokalnim commit-om biva odbijen.
  - `gh api repos/{owner}/{repo}/branches/main/protection` prikazuje `required_approving_review_count >= 1` i imena CI check-ova.
  - `git push --force origin coord` biva odbijen.

### T-0.3 · Engine kostur
- **Vlasnik:** C4 Vuk · **Grana:** `vuk/T-0.3-engine-skeleton` · **Status:** done
- **REQ:** REQ-05, REQ-06, REQ-66, REQ-72, REQ-74, REQ-75
- **Opis:** Flask app factory, `config.py` (sve iz env), `extensions.py` (SQLAlchemy, Migrate, JWT, SocketIO, CORS), `common/` (envelope, greške, paginacija po `conventions.md`), `infra/redis.py` `get_redis()`, `infra/queue.py` `get_queue()`, `GET /api/health`, stub blueprint-i za sve module (P3, P10; PR odobravaju vlasnici tih foldera), Flask-Migrate init, venv + pinovani `requirements*.txt`, pytest/ruff/mypy konfiguracija.
- **Zavisnosti:** blokiran od T-0.1; blokira T-0.4, T-0.5, T-0.7–T-0.10 i sav backend.
- **Prihvatanje:**
  - `GET /api/health` vraća 200 i `{"data": {"db": "ok", "redis": "ok"}}`.
  - Nepostojeća ruta vraća 404 u formatu `{"error": {"code": "NOT_FOUND", ...}}` bez stack trace-a.
  - Test potvrđuje da app ne startuje bez obaveznih env promenljivih (npr. `JWT_SECRET_KEY`).
  - `ruff check`, `ruff format --check`, `mypy`, `pytest` prolaze.

### T-0.4 · Docker Compose
- **Vlasnik:** C4 Vuk · **Grana:** `vuk/T-0.4-docker-compose` · **Status:** todo
- **REQ:** REQ-01, REQ-02, REQ-03, REQ-06, REQ-07, REQ-68, REQ-71, REQ-78
- **Opis:** servisi `client` (nginx + statički build), `engine` (Gunicorn, 1 gevent worker), `postgres`, `redis`, `worker` (RQ), `storm-worker`; healthcheck-ovi; volume za Postgres; `.env.example`; README sa pokretanjem; `client/Dockerfile`, `client/nginx.conf` i `client/public/config.js` (runtime API i Socket URL, generiše se iz env pri startu kontejnera; C4 je vlasnik, C2 ga samo čita).
- **Zavisnosti:** blokiran od T-0.3, T-0.6; blokira T-0.5 (Docker build u CI-ju).
- **Prihvatanje:**
  - `docker compose up --build` → `docker compose ps` pokazuje 6 servisa `healthy`/`running`.
  - Postgres i Redis nisu izloženi van Docker mreže (nema `ports` za njih u podrazumevanom profilu).
  - `.env.example` ne sadrži nijednu tajnu vrednost.

### T-0.5 · GitHub Actions CI
- **Vlasnik:** C4 Vuk · **Grana:** `vuk/T-0.5-ci` · **Status:** todo
- **REQ:** — (proces), podržava REQ-71, REQ-78
- **Opis:** na svakom PR-u: backend (ruff lint, ruff format --check, mypy, pytest unit + integracioni sa Postgres i Redis servisima), klijent (ESLint, Prettier --check, `tsc --noEmit`, Vitest, `vite build`), `docker compose build`, provera jedne Alembic glave, provera atribucije (svi commit-ovi PR-a i opis PR-a ne smeju da sadrže AI `Co-Authored-By` ni „Generated with …“).
- **Zavisnosti:** blokiran od T-0.3, T-0.4, T-0.6; blokira T-0.2 (imena check-ova).
- **Prihvatanje:**
  - PR sa namerno palim testom ima crven CI.
  - PR čiji commit sadrži `Co-Authored-By: Claude ...` ima crven CI.
  - PR sa dve Alembic glave ima crven CI.
  - Integracioni testovi koriste PostgreSQL, ne SQLite.

### T-0.6 · React kostur
- **Vlasnik:** C2 Kiki · **Grana:** `kiki/T-0.6-react-skeleton` · **Status:** done
- **REQ:** REQ-04, REQ-72, REQ-73, REQ-77
- **Opis:** Vite + React + TypeScript, layout, Axios instanca sa JWT interceptorom i centralnim rukovanjem greškama (`error.code`), čitanje runtime `window.__CONFIG__` iz `config.js` (fajl pravi C4 u T-0.4; za lokalni `npm run dev` C2 drži primer u `client/src/app/config.ts` sa podrazumevanim vrednostima), zajedničke komponente (forma, modal, paginacija, prikaz greške), ESLint, Prettier, Vitest.
  Mesta za ostale module (odluka P9), da niko kasnije ne menja `app/`: `app/routes.tsx` skuplja `features/*/routes.tsx` (svaki modul izvozi svoje rute), `app/providers.tsx` montira `AuthProvider` (C1) i `SocketProvider` (C3); interceptor čita i briše token samo preko `features/auth/tokenStorage.ts` (ugovor C1). Prazne stub fajlove u tuđim folderima pravi ovaj task (odluka P10); PR odobravaju vlasnici svih foldera u kojima su stub-ovi, a stub-ovi od merge-a pripadaju vlasniku foldera.
- **Zavisnosti:** blokiran od T-0.1; blokira sav frontend. Puni `config.js` u Docker-u dolazi iz T-0.4.
- **Prihvatanje:**
  - `npm run lint`, `npm run typecheck`, `npm test`, `npm run build` prolaze.
  - Test: interceptor dodaje `Authorization: Bearer` kad token postoji.
  - Test: odgovor 401 briše token (preko `tokenStorage`) i preusmerava na prijavu.
  - API URL se čita iz runtime `config.js`, ne iz build-a.
  - Test: ruta koju izvozi stub `features/*/routes.tsx` pojavljuje se u ruteru bez izmene `app/`.

### T-0.7 · Ugovori i stub-ovi: identitet (C1)
- **Vlasnik:** C1 Musli · **Grana:** `musli/T-0.7-contracts-identity` · **Status:** done
- **REQ:** REQ-08–REQ-21 (ugovor)
- **Opis:** `api/auth.md`, `api/users.md`; tabele korisnika, zahteva za ulogu i slika u `db-schema.md`; svoje Redis ključeve; u `module-interfaces.md`: `login_required`, `role_required`, `verify_socket_token`, `upload_image`, `enqueue_comment_email` kao stub-ovi u kodu; na klijentu ugovor `features/auth/tokenStorage.ts` (`getToken`, `setToken`, `clearToken`) koji koristi C2 interceptor (P9; stub fajl pravi T-0.6, P10).
- **Zavisnosti:** blokiran od T-0.3; blokira T-1.1+.
- **Prihvatanje:** stub-ovi postoje sa potpisima iz ugovora; unit test poziva svaki stub bez greške; ugovor odobren od C2 (review par) i pogođenih članova.

### T-0.8 · Ugovori i stub-ovi: staze i interakcije (C2)
- **Vlasnik:** C2 Kiki · **Grana:** `kiki/T-0.8-contracts-trails` · **Status:** done
- **REQ:** REQ-22–REQ-27, REQ-32, REQ-52, REQ-57, REQ-58 (ugovor)
- **Opis:** `api/trails.md`, `api/social.md`; tabele staza, deonica, oznaka, masiva, ocena, komentara, omiljenih; stub-ovi `get_top_authors(limit)`, `get_author_stats(author_id)`, `invalidate_trail_caches()` (briše `cache:trails:popular` i `cache:authors:top`; zove ga i C1 posle brisanja naloga); svoje Redis ključeve.
- **Zavisnosti:** blokiran od T-0.3; blokira T-1.5+.
- **Prihvatanje:** isto kao T-0.7; ugovor odobren od C1 i C3.

### T-0.9 · Ugovori i stub-ovi: aktivnost, obaveštenja, WebSocket, izveštaji (C3)
- **Vlasnik:** C3 Nikola · **Grana:** `nikola/T-0.9-contracts-activity` · **Status:** done
- **REQ:** REQ-28–REQ-34, REQ-48, REQ-54–REQ-56 (ugovor)
- **Opis:** `api/activity.md`, `api/notifications.md`, `api/reports.md`, `websocket-events.md`; tabele prelazaka, praćenja, obaveštenja (`UNIQUE(user_id, event_key)`), izveštaja; stub-ovi `emit_to_user`, `emit_to_admins`, `emit_to_trail`, `notify_followers`, `get_followed_trails`.
- **Zavisnosti:** blokiran od T-0.3; blokira T-1.8+.
- **Prihvatanje:** isto kao T-0.7; ugovor odobren od C4, C1 i C2.

### T-0.10 · Ugovori i stub-ovi: prognoza; potvrda konvencija (C4)
- **Vlasnik:** C4 Vuk · **Grana:** `vuk/T-0.10-contracts-weather` · **Status:** todo
- **REQ:** REQ-35–REQ-51, REQ-61 (ugovor)
- **Opis:** `api/weather.md`, potvrda ili izmena `conventions.md`, kostur `redis-keys.md`; stub-ovi `get_weather(lat, lon)`, `invalidate_weather_cache(lat, lon)`.
- **Zavisnosti:** blokiran od T-0.3; blokira T-1.10+.
- **Prihvatanje:** `conventions.md` bez oznake DRAFT; stub `get_weather` vraća `{"status": "unavailable", ...}`; ugovor odobren od C3 i C2.

### T-0.11 · Početna migracija cele šeme
- **Vlasnik:** C4 Vuk · **Grana:** `vuk/T-0.11-initial-schema` · **Status:** todo
- **REQ:** REQ-71 (PostgreSQL), REQ-72
- **Opis:** posle merge-a modela C1/C2/C3: `flask db migrate -m "initial schema"` na svežem `main`-u, ručni pregled (FK redosled, CHECK, indeksi), `upgrade` + `downgrade` na čistom Postgres-u, integracioni test da sve tabele postoje. Vidi `PLAN.md` (talas 1.5).
- **Zavisnosti:** blokiran od T-0.7, T-0.8, T-0.9, T-0.12; blokira sve funkcionalnosti nad bazom.
- **Prihvatanje:** `\dt` prikazuje sve tabele iz `db-schema.md`; jedna Alembic glava; `downgrade base` radi.

### T-0.12 · Registar modela
- **Vlasnik:** C4 Vuk · **Grana:** `vuk/T-0.12-model-registry` · **Status:** todo
- **REQ:** REQ-71
- **Opis:** `engine/app/models.py` importuje sve `*/models.py` (prazni stub fajlovi po P10); `migrations/env.py` `target_metadata = db.metadata`. Ide PRE modela ostalih članova.
- **Zavisnosti:** blokiran od T-0.3; blokira T-0.11.
- **Prihvatanje:** `db.metadata.tables` sadrži tabele svih modula; testovi prolaze.

---

## Iteracija 1 — prijava, staze, real-time osnova, prognoza

**Cilj:** korisnik se registruje, prijavljuje i odjavljuje; autor (iz seed-a) objavljuje stazu; stranica staze prikazuje prognozu; WebSocket veza radi.
**Demo:** registracija → prijava → 3 pogrešne prijave → blokada → seed autor kreira stazu → detalj staze sa prognozom → odjava (token više ne važi).
**Prihvatanje iteracije:** svi T-1.x `done`; demo prolazi na `docker compose up --build` iz čistog stanja.

### T-1.1 · Registracija i model korisnika
- **Vlasnik:** C1 Musli · **Grana:** `musli/T-1.1-registration` · **Status:** done
- **REQ:** REQ-12, REQ-13, REQ-69, REQ-70
- **Opis:** model korisnika (sva polja iz REQ-12, uloga, datum pridruživanja), registracija sa Marshmallow validacijom, argon2id heš; `users.seed()` za Iteraciju 1: admin (email i lozinka iz env), jedan autor, jedan planinar (lozinke iz env, ne u kodu).
- **Zavisnosti:** blokiran od T-0.7; blokira T-1.2, T-1.12, T-2.1, T-2.2.
- **Prihvatanje:**
  - `POST /api/auth/register` sa ispravnim podacima → 201, uloga `hiker`.
  - Isti email ponovo → 409; nedostajuće polje → 422 sa `details`.
  - U bazi lozinka nije čitljiva i počinje sa `$argon2id$`.
  - `users.seed()` pozvan dvaput pravi po jedan nalog svake uloge (bez duplikata).

### T-1.2 · Prijava, blokada, odjava, dekoratori
- **Vlasnik:** C1 Musli · **Grana:** `musli/T-1.2-login-jwt` · **Status:** done
- **REQ:** REQ-07, REQ-08, REQ-09, REQ-10, REQ-11
- **Opis:** JWT prijava (token nosi samo id i `jti`), `auth:fail:{email}` i `auth:lock:{email}` sa TTL-om, odjava kroz `auth:blacklist:{jti}`, pravi `login_required`, `role_required`, `verify_socket_token` (uloga iz baze pri svakom zahtevu).
- **Zavisnosti:** blokiran od T-1.1; blokira sve zaštićene rute i T-1.8.
- **Prihvatanje:**
  - Ispravna prijava → 200 sa tokenom.
  - 3 pogrešne prijave (i za nepostojeći email) → 4. pokušaj 423, `TTL auth:lock:{email}` > 0 i ≤ konfigurisane vrednosti.
  - Posle odjave isti token → 401; `TTL auth:blacklist:{jti}` ≈ preostalo trajanje tokena.
  - Ruta sa `role_required("author")` za planinara → 403.

### T-1.3 · Auth frontend
- **Vlasnik:** C1 Musli · **Grana:** `musli/T-1.3-auth-ui` · **Status:** done
- **REQ:** REQ-08, REQ-12, REQ-69
- **Opis:** pravi `AuthProvider`/`AuthContext` i `tokenStorage`, `ProtectedRoute`, `RoleRoute`, stranice registracije i prijave sa klijentskom validacijom, prikaz blokade, dugme „Odjava“ (poziva logout endpoint i briše token).
- **Zavisnosti:** blokiran od T-0.6, T-1.2.
- **Prihvatanje:** Vitest: forma ne šalje zahtev sa neispravnim emailom; `ProtectedRoute` preusmerava neprijavljenog; poruka za 423 prikazuje vreme blokade; klik na „Odjava“ zove `POST /api/auth/logout`, briše token i vodi na prijavu.

### T-1.4 · Servis za čuvanje slika (u bazi)
- **Vlasnik:** C1 Musli · **Grana:** `musli/T-1.4-image-storage` · **Status:** done
- **REQ:** REQ-21, REQ-23, REQ-28, REQ-52 (slike), REQ-65 (odluka O3)
- **Opis:** interfejs `ImageStorage` + implementacija u PostgreSQL-u; `upload_image(file) -> url`; endpoint za čitanje slike; provera tipa po sadržaju (JPEG/PNG/WebP) i veličine (≤ 5 MB).
- **Zavisnosti:** blokiran od T-0.7; blokira T-2.1, T-1.5 (slika staze), T-2.6, T-2.10.
- **Prihvatanje:** PNG od 1 MB → 201 i URL koji vraća istu sliku; 6 MB → 413; `.png` fajl koji je zapravo tekst → 415.

### T-1.5 · Model i CRUD staze
- **Vlasnik:** C2 Kiki · **Grana:** `kiki/T-1.5-trail-crud` · **Status:** done
- **REQ:** REQ-22, REQ-23, REQ-24, REQ-25, REQ-69
- **Opis:** modeli staze, deonica, oznaka (spojna tabela), masiva; CRUD sa svim poljima; koordinate obavezne i u opsegu; izmena/brisanje samo vlasnik.
- **Zavisnosti:** blokiran od T-0.8, T-1.2, T-1.4 (slika staze); blokira T-1.6, T-1.7, T-1.10 (koordinate), sve iz Iteracije 2 vezano za stazu.
- **Prihvatanje:**
  - Planinar `POST /api/trails` → 403; autor → 201.
  - `lat` = 91 → 422; bez koordinata → 422.
  - Drugi autor `PUT`/`DELETE` → 403; vlasnik `DELETE` → 204 i kaskadno brisanje deonica i oznaka.

### T-1.6 · Lista staza, pretraga, filteri, paginacija
- **Vlasnik:** C2 Kiki · **Grana:** `kiki/T-1.6-trail-list` · **Status:** review
- **REQ:** REQ-23 (pregled)
- **Opis:** `GET /api/trails` sa `q`, filterima (masiv, težina, tip) i paginacijom po `conventions.md`.
- **Zavisnosti:** blokiran od T-1.5.
- **Prihvatanje:** filter `difficulty=hard` vraća samo zahtevne; `meta.total` tačan; `per_page=500` → 422 (`conventions.md` §4, zajednički helper).

### T-1.7 · Frontend staza
- **Vlasnik:** C2 Kiki · **Grana:** `kiki/T-1.7-trail-ui` · **Status:** review
- **REQ:** REQ-23, REQ-24, REQ-25, REQ-69
- **Opis:** lista sa filterima, stranica detalja, forma za kreiranje i izmenu sa validacijom, mesto za `<WeatherWidget>`, `<TrailLogs>`, `<FollowButton>`.
- **Zavisnosti:** blokiran od T-0.6, T-1.5, T-1.6.
- **Prihvatanje:** Vitest: forma odbija prazne koordinate; dugmad za izmenu/brisanje vidljiva samo vlasniku.

### T-1.8 · WebSocket server i klijent
- **Vlasnik:** C3 Nikola · **Grana:** `nikola/T-1.8-realtime` · **Status:** in-progress
- **REQ:** REQ-04, REQ-19, REQ-34, REQ-46 (infrastruktura)
- **Opis:** Flask-SocketIO sa Redis message queue, handshake preko `verify_socket_token`, sobe `user:{id}`, `admins`, `trail:{id}`, pravi `emit_to_*`; klijent `SocketContext` (ponovno povezivanje) i toast.
- **Zavisnosti:** blokiran od T-0.9, T-1.2; blokira T-1.9, T-2.2, T-2.11, T-3.7.
- **Prihvatanje:** konekcija bez tokena ili sa blacklisted tokenom odbijena; `emit_to_user` iz RQ worker procesa stiže klijentu (integracioni test sa dva procesa); planinar ne ulazi u sobu `admins`.

### T-1.9 · Obaveštenja
- **Vlasnik:** C3 Nikola · **Grana:** `nikola/T-1.9-notifications` · **Status:** in-progress
- **REQ:** REQ-34, REQ-48
- **Opis:** model sa `event_key` i `UNIQUE(user_id, event_key)`, `create_notification`, pravi `notify_followers` (upis u bazu za sve pratioce + emit), endpointi lista / pročitano / sve pročitano, zvonce na klijentu.
- **Zavisnosti:** blokiran od T-1.8; blokira T-2.11, T-3.7.
- **Prihvatanje:** dva poziva `notify_followers` sa istim `event_key` → po jedan red po korisniku; neprijavljen pratilac vidi obaveštenje u `GET /api/notifications` posle prijave.

### T-1.10 · Prognoza: klijent, keš, endpoint
- **Vlasnik:** C4 Vuk · **Grana:** `vuk/T-1.10-weather-cache` · **Status:** todo
- **REQ:** REQ-35, REQ-36, REQ-37, REQ-38, REQ-39, REQ-40, REQ-59, REQ-62
- **Opis:** Open-Meteo klijent sa timeout-om; `get_weather` sa `weather:current:{lat}:{lon}` (npr. 30 min) i `weather:stale:{lat}:{lon}` (npr. 6 h), koordinate na 2 decimale; pravi `invalidate_weather_cache`; `GET /api/trails/{id}/weather`.
- **Zavisnosti:** blokiran od T-0.10, T-1.5; blokira T-1.11, T-2.9, T-2.13.
- **Prihvatanje:**
  - Dve staze sa koordinatama 43.3851/22.6829 i 43.3899/22.6801 dele jedan ključ `weather:current:43.39:22.68`.
  - Drugi poziv u roku TTL-a ne zove API (mock brojač poziva = 1).
  - Timeout klijenta je postavljen (test sa sporim mock serverom).
  - Sveži ključ istekao, rezervna kopija postoji, API vraća grešku → odgovor 200 sa `status: stale` i podacima iz rezervne kopije (REQ-39).

### T-1.11 · WeatherWidget
- **Vlasnik:** C4 Vuk · **Grana:** `vuk/T-1.11-weather-widget` · **Status:** todo
- **REQ:** REQ-35, REQ-42, REQ-44
- **Opis:** `<WeatherWidget trailId>`: trenutno (temperatura, vetar, padavine, vidljivost), 3 dana, stanja „podaci možda nisu aktuelni“ i „prognoza trenutno nije dostupna“.
- **Zavisnosti:** blokiran od T-0.6, T-1.10.
- **Prihvatanje:** Vitest za sva tri statusa (`ok`, `stale`, `unavailable`); greška widgeta ne ruši ostatak stranice (error boundary).

### T-1.12 · Seed okvir i admin nalog
- **Vlasnik:** C4 Vuk · **Grana:** `vuk/T-1.12-seed-framework` · **Status:** todo
- **REQ:** REQ-76
- **Opis:** samo okvir: `scripts/seed.py` poziva `seed()` svakog modula redom (modul bez seed-a se preskače); podatke daje vlasnik modula (`users.seed()` iz T-1.1). Admin nalog postoji samo kroz seed (lozinka iz env).
- **Zavisnosti:** blokiran od T-1.1, T-1.2 (prijava za proveru).
- **Prihvatanje:** `docker compose exec engine python scripts/seed.py` dvaput zaredom ne pravi duplikate; admin može da se prijavi.

---

## Iteracija 2 — interakcije, dnevnik, praćenje, uloge, breaker

**Cilj:** sve funkcionalnosti nad stazom i nalogom rade, uključujući imejl i real-time; prognoza preživljava pad API-ja.
**Demo:** planinar traži ulogu autora → admin vidi zahtev uživo → odobri → imejl u Mailtrap-u → korisnik postaje autor; komentar → imejl autoru staze; pratilac dobija toast kad neko zabeleži prelazak; lažan URL API-ja → widget pokazuje „možda nisu aktuelni“, ostatak stranice radi.
**Prihvatanje iteracije:** svi T-2.x `done`; demo prolazi.

### T-2.1 · Profil i slika profila
- **Vlasnik:** C1 Musli · **Grana:** `musli/T-2.1-profile` · **Status:** done (PR #22)
- **REQ:** REQ-20, REQ-21
- **Opis:** pregled i izmena svih podataka profila (email jedinstven), upload avatara preko `upload_image`; stranica profila.
- **Zavisnosti:** blokiran od T-1.2, T-1.4.
- **Prihvatanje:** `PATCH /api/users/me` menja polja → 200; tuđi email → 409; korisnik ne može da menja tuđi profil (403).

### T-2.2 · Zahtev za ulogu autora i admin backend
- **Vlasnik:** C1 Musli · **Grana:** `musli/T-2.2-author-requests` · **Status:** review (PR #30)
- **REQ:** REQ-14, REQ-15, REQ-16, REQ-17, REQ-19
- **Opis:** zahtev (najviše jedan aktivan), admin lista korisnika, brisanje naloga (ne sebe; posle brisanja poziva `invalidate_trail_caches()` jer kaskada briše staze i ocene), odobravanje/odbijanje (razlog obavezan), `emit_to_admins` pri novom zahtevu i `emit_to_user` posle odluke.
- **Zavisnosti:** blokiran od T-1.2, T-1.8; blokira T-2.3, T-2.4.
- **Prihvatanje:** drugi aktivan zahtev → 409; odbijanje bez razloga → 422; posle odobrenja sledeći zahtev korisnika ima ulogu autora bez nove prijave; admin briše sebe → 403; brisanje naloga poziva `invalidate_trail_caches()` (mock); test hvata `emit_to_admins` događaj.

### T-2.3 · Imejl (RQ)
- **Vlasnik:** C1 Musli · **Grana:** `musli/T-2.3-email` · **Status:** todo
- **REQ:** REQ-18, REQ-53, REQ-63
- **Opis:** SMTP konfiguracija iz env, RQ zadaci `send_role_decision_email`, `send_comment_email`, šabloni, pravi `enqueue_comment_email` (bez slanja ako je komentator autor staze).
- **Zavisnosti:** blokiran od T-2.2, T-0.4 (worker); T-2.6 ne čeka ovaj task (koristi stub `enqueue_comment_email`), samo end-to-end imejl za komentar.
- **Prihvatanje:** HTTP zahtev za odluku vraća odgovor pre slanja imejla (zadatak u redu); test sa lažnim SMTP-om proverava primaoca i sadržaj; retry po `conventions.md`.

### T-2.4 · Admin frontend i dugme za ulogu autora
- **Vlasnik:** C1 Musli · **Grana:** `musli/T-2.4-admin-ui` · **Status:** todo
- **REQ:** REQ-14, REQ-15, REQ-16, REQ-17, REQ-19
- **Opis:** lista korisnika sa brisanjem, lista zahteva koja se osvežava uživo, dijalog odluke sa razlogom, dugme „Zatraži ulogu autora“.
- **Zavisnosti:** blokiran od T-2.2, T-1.8.
- **Prihvatanje:** Vitest: novi socket događaj dodaje zahtev u listu bez osvežavanja; dijalog odbijanja ne šalje bez razloga.

### T-2.5 · Ocene
- **Vlasnik:** C2 Kiki · **Grana:** `kiki/T-2.5-ratings` · **Status:** todo
- **REQ:** REQ-26
- **Opis:** ocena 1–5, jedna po korisniku po stazi (ponovna = izmena), autor ne ocenjuje svoju stazu (K1).
- **Zavisnosti:** blokiran od T-1.5; blokira T-3.1, T-3.2.
- **Prihvatanje:** ocena 6 → 422; druga ocena istog korisnika menja postojeću (jedan red); autor ocenjuje svoju stazu → 403.

### T-2.6 · Komentari
- **Vlasnik:** C2 Kiki · **Grana:** `kiki/T-2.6-comments` · **Status:** todo
- **REQ:** REQ-27, REQ-52, REQ-53
- **Opis:** komentar (naslov, tekst, opciona slika), posle čuvanja `enqueue_comment_email(comment_id)`.
- **Zavisnosti:** blokiran od T-1.5, T-1.4; integracija sa T-2.3 (do tada stub).
- **Prihvatanje:** bez naslova → 422; posle komentara u redu postoji tačno jedan imejl zadatak; komentar autora na sopstvenoj stazi → 201 i nijedan zadatak.

### T-2.7 · Omiljene staze
- **Vlasnik:** C2 Kiki · **Grana:** `kiki/T-2.7-favorites` · **Status:** todo
- **REQ:** REQ-27, REQ-32
- **Opis:** dodaj/ukloni omiljenu, lista „Moje omiljene“.
- **Zavisnosti:** blokiran od T-1.5; blokira T-3.1.
- **Prihvatanje:** dvostruko dodavanje ne pravi duplikat; lista vraća samo staze tog korisnika.

### T-2.8 · Frontend interakcija i spajanje stranice staze
- **Vlasnik:** C2 Kiki · **Grana:** `kiki/T-2.8-social-ui` · **Status:** todo
- **REQ:** REQ-26, REQ-27, REQ-32, REQ-52
- **Opis:** ocena zvezdicama, komentari, stranica omiljenih; na detalj staze postavlja `<TrailLogs>`, `<FollowButton>` (C3) i `<WeatherWidget>` (C4).
- **Zavisnosti:** blokiran od T-2.5, T-2.6, T-2.7, T-1.11, T-2.12.
- **Prihvatanje:** Vitest: zvezdice skrivene autoru staze; detalj staze renderuje sve tri ugrađene komponente.

### T-2.9 · Brisanje keša prognoze pri izmeni koordinata
- **Vlasnik:** C2 Kiki · **Grana:** `kiki/T-2.9-weather-invalidation` · **Status:** todo
- **REQ:** REQ-62
- **Opis:** izmena koordinata vrha poziva `invalidate_weather_cache` za staru i novu lokaciju.
- **Zavisnosti:** blokiran od T-1.5, T-1.10.
- **Prihvatanje:** posle izmene koordinata ključevi `weather:current:*` za staru i novu lokaciju ne postoje; izmena bez promene koordinata ne briše keš.

### T-2.10 · Dnevnik prelazaka i rekord
- **Vlasnik:** C3 Nikola · **Grana:** `nikola/T-2.10-traversal-log` · **Status:** todo
- **REQ:** REQ-28, REQ-29, REQ-30, REQ-31
- **Opis:** CRUD svojih zapisa (vreme u minutima, uslovi kao enum, opciona slika), lista po stazi, rekord = najbrži zapis svih korisnika (računa se, ne čuva).
- **Zavisnosti:** blokiran od T-0.9, T-1.5, T-1.4; blokira T-2.11, T-3.4, T-3.6.
- **Prihvatanje:** tuđi zapis `PUT`/`DELETE` → 403; vremenski uslov „vetar“ → 422; posle brisanja najbržeg zapisa rekord je sledeći najbrži.

### T-2.11 · Praćenje i obaveštenje o novom prelasku
- **Vlasnik:** C3 Nikola · **Grana:** `nikola/T-2.11-follow` · **Status:** todo
- **REQ:** REQ-33, REQ-34
- **Opis:** prati / ne prati, lista praćenih, pravi `get_followed_trails`; nov prelazak poziva `notify_followers`.
- **Zavisnosti:** blokiran od T-2.10, T-1.9; blokira T-3.7.
- **Prihvatanje:** posle novog prelaska svaki pratilac ima red u obaveštenjima i prijavljeni dobija socket događaj; nepratilac ne dobija ništa.

### T-2.12 · Frontend aktivnosti
- **Vlasnik:** C3 Nikola · **Grana:** `nikola/T-2.12-activity-ui` · **Status:** todo
- **REQ:** REQ-28–REQ-31, REQ-33, REQ-34
- **Opis:** `<TrailLogs>` (lista, rekord, forma), `<FollowButton>`, stranica „Moji prelasci“.
- **Zavisnosti:** blokiran od T-2.10, T-2.11, T-0.6; blokira T-2.8.
- **Prihvatanje:** Vitest: forma odbija negativnu distancu; rekord je istaknut; dugme menja stanje prati/ne prati.

### T-2.13 · Circuit breaker
- **Vlasnik:** C4 Vuk · **Grana:** `vuk/T-2.13-circuit-breaker` · **Status:** todo
- **REQ:** REQ-40, REQ-41, REQ-42, REQ-43, REQ-44, REQ-59
- **Opis:** tri stanja u Redis-u (`weather:breaker:*` sa TTL-om), prag grešaka i pauza iz konfiguracije, jedan probni poziv u poluotvorenom stanju; otvoren → `stale` ili `unavailable`.
- **Zavisnosti:** blokiran od T-1.10; blokira T-3.7.
- **Prihvatanje:** posle praga uzastopnih grešaka sledeći poziv ne ide ka API-ju; posle pauze tačno jedan probni poziv; uspeh → zatvoren, neuspeh → otvoren; dva procesa vide isto stanje; greška API-ja dok je breaker zatvoren i dalje vraća rezervnu kopiju sa `status: stale` (REQ-39).

### T-2.14 · RQ worker: retry i timeout
- **Vlasnik:** C4 Vuk · **Grana:** `vuk/T-2.14-rq-worker` · **Status:** todo
- **REQ:** REQ-63
- **Opis:** worker kontejner sa podrazumevanim retry/timeout vrednostima iz `conventions.md`, logovanje palih zadataka bez ličnih podataka.
- **Zavisnosti:** blokiran od T-0.4.
- **Prihvatanje:** zadatak koji pada se ponavlja po pravilu i završava u failed registry posle poslednjeg pokušaja.

---

## Iteracija 3 — keš, nevreme, izveštaji, profil autora, više računara

**Cilj:** sve bodovane stavke za Redis, procese i više računara rade.
**Demo:** popularne staze i top autori iz keša (drugi poziv bez SQL upita), nova ocena menja listu; storm worker (sa lažnom prognozom) šalje upozorenje pratiocima jednom; admin generiše PDF; klijent na drugom računaru radi sa Engine-om na prvom.
**Prihvatanje iteracije:** svi T-3.x `done`; svaki Redis ključ je u `redis-keys.md` sa TTL-om i pravilom invalidacije.

### T-3.1 · Popularne staze (keš)
- **Vlasnik:** C2 Kiki · **Grana:** `kiki/T-3.1-popular-cache` · **Status:** todo
- **REQ:** REQ-57, REQ-60, REQ-61
- **Opis:** rang po broju omiljenih, pa po prosečnoj oceni (O1); `cache:trails:popular` (TTL npr. 5 min); invalidacija na omiljene, ocenu, novu, izmenjenu i obrisanu stazu (W2); pravi `invalidate_trail_caches()`.
- **Zavisnosti:** blokiran od T-2.5, T-2.7.
- **Prihvatanje:** drugi poziv u roku TTL-a ne radi SQL upit; posle nove ocene, nove staze ili `invalidate_trail_caches()` ključ ne postoji.

### T-3.2 · Top autori i statistika autora
- **Vlasnik:** C2 Kiki · **Grana:** `kiki/T-3.2-top-authors` · **Status:** todo
- **REQ:** REQ-54, REQ-56, REQ-58, REQ-60, REQ-61
- **Opis:** pravi `get_top_authors(limit)` (prosek svih ocena, O2) sa `cache:authors:top` (TTL npr. 10 min), invalidacija na ocenu, novu i obrisanu stazu i kroz `invalidate_trail_caches()`; pravi `get_author_stats(author_id)`.
- **Zavisnosti:** blokiran od T-2.5; blokira T-3.4, T-3.6.
- **Prihvatanje:** autor bez ocena nije u listi; prosek se računa po svim ocenama (test sa 2 staze i različitim brojem ocena); posle nove ocene ili `invalidate_trail_caches()` keš je obrisan.

### T-3.3 · Frontend popularnih staza
- **Vlasnik:** C2 Kiki · **Grana:** `kiki/T-3.3-popular-ui` · **Status:** todo
- **REQ:** REQ-57
- **Opis:** stranica (ili sekcija početne) „Popularne staze“ sa listom iz `GET` endpointa za popularne staze, link na detalj staze.
- **Zavisnosti:** blokiran od T-3.1.
- **Prihvatanje:** Vitest: lista se prikazuje u redosledu iz API-ja; prazna lista prikazuje poruku umesto greške.

### T-3.4 · Profil autora
- **Vlasnik:** C3 Nikola · **Grana:** `nikola/T-3.4-author-profile` · **Status:** todo
- **REQ:** REQ-54
- **Opis:** osnovni podaci, datum pridruživanja, `get_author_stats`, najviši osvojeni vrh iz dnevnika; stranica profila.
- **Zavisnosti:** blokiran od T-3.2, T-2.10.
- **Prihvatanje:** najviši vrh = najveća nadmorska visina među stazama iz autorovog dnevnika; autor bez zapisa → polje prazno, bez greške.

### T-3.5 · Admin statistika
- **Vlasnik:** C3 Nikola · **Grana:** `nikola/T-3.5-admin-stats` · **Status:** todo
- **REQ:** REQ-55
- **Opis:** broj korisnika po ulozi i broj staza; admin stranica.
- **Zavisnosti:** blokiran od T-1.1, T-1.5.
- **Prihvatanje:** brojevi se poklapaju sa seed podacima; planinar → 403.

### T-3.6 · PDF izveštaj
- **Vlasnik:** C3 Nikola · **Grana:** `nikola/T-3.6-pdf-report` · **Status:** todo
- **REQ:** REQ-56, REQ-63
- **Opis:** RQ zadatak (ReportLab + DejaVu font): top 5 autora (`get_top_authors(5)`), najposećeniji masiv, ukupan broj prelazaka; tabela `reports`, status, preuzimanje; admin UI: dugme „Generiši izveštaj“, prikaz statusa (na čekanju / gotov / neuspeo) i link za preuzimanje.
- **Zavisnosti:** blokiran od T-3.2, T-2.10, T-2.14.
- **Prihvatanje:** `POST /api/reports` → 202; status prelazi u `done`; preuzet fajl je validan PDF sa tekstom „č ć š đ ž“; planinar → 403; Vitest: posle klika status se prikazuje, a link za preuzimanje se pojavljuje tek kad je status `done`.

### T-3.7 · Storm worker
- **Vlasnik:** C4 Vuk · **Grana:** `vuk/T-3.7-storm-worker` · **Status:** todo
- **REQ:** REQ-45, REQ-46, REQ-47, REQ-48, REQ-49, REQ-50, REQ-51, REQ-59, REQ-63
- **Opis:** periodična provera (npr. 30 min) staza iz `get_followed_trails`, pragovi iz konfiguracije, isti keš i breaker (K2), dedupe `storm:sent:{trail_id}:{event_type}:{date}` (W1), `notify_followers` sa nazivom staze i vrstom nevremena, `storm:scheduler:lock`.
- **Zavisnosti:** blokiran od T-2.11, T-2.13, T-1.9.
- **Prihvatanje:** lažna prognoza sa vetrom iznad praga → svaki pratilac dobija tačno jedno obaveštenje i u dva uzastopna ciklusa; breaker otvoren → ciklus preskočen, nijedno obaveštenje; dva storm procesa → samo jedan radi ciklus (lock).

### T-3.8 · Redis ključevi i strategija invalidacije
- **Vlasnik:** C4 Vuk · **Grana:** `vuk/T-3.8-redis-keys-doc` · **Status:** todo
- **REQ:** REQ-61, REQ-62
- **Opis:** `redis-keys.md` kompletan: svaki ključ, vlasnik, TTL, pravilo invalidacije; provera da svaki ključ u kodu ima TTL.
- **Zavisnosti:** blokiran od T-3.1, T-3.2, T-3.7.
- **Prihvatanje:** test pretražuje kod za Redis `set` pozive bez TTL-a i pada ako nađe nedokumentovan.

### T-3.9 · Rad na više računara
- **Vlasnik:** C4 Vuk · **Grana:** `vuk/T-3.9-multi-machine` · **Status:** todo
- **REQ:** REQ-67, REQ-79
- **Opis:** Engine na `0.0.0.0`, vrednosti u runtime `config.js` (iz T-0.4) za Engine na drugom računaru, CORS samo za URL klijenta, uputstvo za firewall u README-u.
- **Zavisnosti:** blokiran od T-0.4, T-0.6.
- **Prihvatanje:** zahtev sa porekla koje nije u CORS listi nema `Access-Control-Allow-Origin`; ručni test: klijent na računaru B radi sa Engine-om na računaru A (opisan u README-u).

---

## Iteracija 4 — test podaci i priprema odbrane

**Cilj:** pripremljeni podaci za odbranu i proba celog sistema na više računara.
**Demo:** čista instalacija + seed → svaki član prolazi svoj demo scenario iz Iteracija 1–3.
**Prihvatanje iteracije:** svi REQ iz matrice imaju bar jedan `done` task; proba odbrane prošla.

### T-4.1 · Seed: korisnici
- **Vlasnik:** C1 Musli · **Grana:** `musli/T-4.1-seed-users` · **Status:** todo
- **REQ:** REQ-76
- **Opis:** admin, autori, planinari, zahtevi na čekanju.
- **Zavisnosti:** blokiran od T-1.12, T-2.2.
- **Prihvatanje:** seed je idempotentan; svaka uloga ima bar 2 naloga.

### T-4.2 · Seed: staze i interakcije
- **Vlasnik:** C2 Kiki · **Grana:** `kiki/T-4.2-seed-trails` · **Status:** todo
- **REQ:** REQ-76
- **Opis:** staze na više masiva (neke sa istim vrhom), ocene, komentari, omiljene.
- **Zavisnosti:** blokiran od T-4.1.
- **Prihvatanje:** bar dve staze dele zaokružene koordinate; top lista ima bar 5 autora.

### T-4.3 · Seed: aktivnost
- **Vlasnik:** C3 Nikola · **Grana:** `nikola/T-4.3-seed-activity` · **Status:** todo
- **REQ:** REQ-76
- **Opis:** prelasci, praćenja, obaveštenja.
- **Zavisnosti:** blokiran od T-4.2.
- **Prihvatanje:** svaka seed staza ima bar jedan prelazak; PDF iz seed podataka ima sve tri stavke popunjene.

### T-4.4 · Seed orkestracija i proba na više računara
- **Vlasnik:** C4 Vuk · **Grana:** `vuk/T-4.4-defense-rehearsal` · **Status:** todo
- **REQ:** REQ-76, REQ-79
- **Opis:** jedna komanda za čist start + seed; proba sa bar dva računara; demo konfiguracija za nevreme (prag koji okida upozorenje).
- **Zavisnosti:** blokiran od T-4.1, T-4.2, T-4.3, T-3.9.
- **Prihvatanje:** `docker compose down -v && docker compose up --build` + seed radi bez ručnih koraka; zapisnik probe u README-u.

### T-4.5 · Provera pokrivenosti zahteva
- **Vlasnik:** C1 Musli (koordinira, učestvuju svi) · **Grana:** `musli/T-4.5-req-check` · **Status:** todo
- **REQ:** svi
- **Opis:** prolaz kroz matricu pokrivenosti; svaki član potvrđuje svoje REQ-ove na živom sistemu.
- **Zavisnosti:** blokiran od T-4.4.
- **Prihvatanje:** u PR-u ovog taska postoji tabela (kopija matrice) gde svaki REQ ima kolone „potvrdio“ (C<n>) i „kako“ (test ili ručni korak); nijedan red nije prazan.

### T-4.6 · [opciono] Javni deployment
- **Vlasnik:** C4 Vuk · **Grana:** `vuk/T-4.6-deploy` · **Status:** todo
- **REQ:** REQ-64, REQ-68
- **Opis:** samo ako ostane vremena, posle T-4.5.
- **Zavisnosti:** blokiran od T-4.5.
- **Prihvatanje:** javni URL radi; tajne su samo u podešavanjima servisa.

---

## Matrica pokrivenosti (REQ → task)

| REQ | Taskovi | | REQ | Taskovi |
|---|---|---|---|---|
| REQ-01 | T-0.4 | | REQ-41 | T-2.13 |
| REQ-02 | T-0.4 | | REQ-42 | T-2.13, T-1.11 |
| REQ-03 | T-0.4 | | REQ-43 | T-2.13 |
| REQ-04 | T-0.6, T-1.8 | | REQ-44 | T-2.13, T-1.11 |
| REQ-05 | T-0.3 | | REQ-45 | T-3.7 |
| REQ-06 | T-0.3, T-0.4 | | REQ-46 | T-3.7, T-1.8 |
| REQ-07 | T-0.4, T-1.2 | | REQ-47 | T-3.7 |
| REQ-08 | T-1.2, T-1.3 | | REQ-48 | T-1.9, T-3.7 |
| REQ-09 | T-1.2 | | REQ-49 | T-3.7 |
| REQ-10 | T-1.2 | | REQ-50 | T-3.7 |
| REQ-11 | T-1.2 | | REQ-51 | T-3.7 |
| REQ-12 | T-1.1, T-1.3 | | REQ-52 | T-2.6, T-2.8, T-1.4 |
| REQ-13 | T-1.1 | | REQ-53 | T-2.3, T-2.6 |
| REQ-14 | T-2.2, T-2.4 | | REQ-54 | T-3.4, T-3.2 |
| REQ-15 | T-2.2, T-2.4 | | REQ-55 | T-3.5 |
| REQ-16 | T-2.2, T-2.4 | | REQ-56 | T-3.6, T-3.2 |
| REQ-17 | T-2.2, T-2.4 | | REQ-57 | T-3.1, T-3.3 |
| REQ-18 | T-2.3 | | REQ-58 | T-3.2 |
| REQ-19 | T-2.2, T-2.4, T-1.8 | | REQ-59 | T-1.10, T-2.13, T-3.7 |
| REQ-20 | T-2.1 | | REQ-60 | T-3.1, T-3.2 |
| REQ-21 | T-2.1, T-1.4 | | REQ-61 | T-3.8, T-3.1, T-3.2 |
| REQ-22 | T-1.5 | | REQ-62 | T-1.10, T-2.9, T-3.8 |
| REQ-23 | T-1.5, T-1.6, T-1.7, T-1.4 | | REQ-63 | T-2.3, T-2.14, T-3.6, T-3.7 |
| REQ-24 | T-1.5, T-1.7 | | REQ-64 | T-4.6 `[opciono]` |
| REQ-25 | T-1.5, T-1.7 | | REQ-65 | T-1.4 `[opciono]` — ispunjeno odlukom O3 (slike u bazi) |
| REQ-26 | T-2.5, T-2.8 | | REQ-66 | T-0.3 `[opciono u spec, radi se — W3]` |
| REQ-27 | T-2.6, T-2.7, T-2.8 | | REQ-67 | T-3.9 `[opciono u spec, radi se — W3]` |
| REQ-28 | T-2.10, T-2.12, T-1.4 | | REQ-68 | T-0.4, T-4.6 `[opciono]` |
| REQ-29 | T-2.10, T-2.12 | | REQ-69 | T-1.1, T-1.3, T-1.5, T-1.7 (+ svaki endpoint) |
| REQ-30 | T-2.10, T-2.12 | | REQ-70 | T-1.1 |
| REQ-31 | T-2.10, T-2.12 | | REQ-71 | T-0.4, T-0.5 |
| REQ-32 | T-2.7, T-2.8 | | REQ-72 | T-0.3, T-0.6 |
| REQ-33 | T-2.11, T-2.12 | | REQ-73 | T-0.6 |
| REQ-34 | T-2.11, T-1.9, T-1.8, T-2.12 | | REQ-74 | T-0.3 |
| REQ-35 | T-1.10, T-1.11 | | REQ-75 | T-0.3 |
| REQ-36 | T-1.10 | | REQ-76 | T-1.12, T-4.1, T-4.2, T-4.3, T-4.4 |
| REQ-37 | T-1.10 | | REQ-77 | T-0.6 |
| REQ-38 | T-1.10 | | REQ-78 | T-0.4, T-0.5 |
| REQ-39 | T-1.10 | | REQ-79 | T-3.9, T-4.4 |
| REQ-40 | T-1.10, T-2.13 | | | |

**REQ bez taska:** nema. Svih 79 REQ-ova je mapirano.

## Opterećenje po članu

| Član | It. 0 | It. 1 | It. 2 | It. 3 | It. 4 | Ukupno |
|---|---|---|---|---|---|---|
| C1 Musli | 3 (T-0.1, 0.2, 0.7) | 4 | 4 | **0** | 2 | 13 |
| C2 Kiki | 2 (T-0.6, 0.8) | 3 | 5 | 3 | 1 | 14 |
| C3 Nikola | 1 (T-0.9) | 2 | 3 | 3 | 1 | 10 |
| C4 Vuk | 4 (T-0.3, 0.4, 0.5, 0.10) | 3 | 2 | 3 | 1 (+1 opciono) | 13 (+1) |

**Rupe i preklapanja u originalnoj podeli rada** (samo istaknuto, ništa nije promenjeno bez odobrenja):

1. **C1 nema nijedan task u Iteraciji 3.** Njegov modul je gotov posle Iteracije 2. Mogućnosti za razgovor: C1 radi review/sigurnosni pregled za druge, ili preuzima deo C2 frontenda.
2. **C4 je na kritičnom putu.** Iteracija 0 (engine kostur, Docker, CI) blokira sve ostale; u Iteraciji 3 nosi storm worker i više računara. Kašnjenje C4 kasni ceo tim. CI je dodat C4 odlukom P5 (nije bio u podeli rada).
3. **C2 ima najviše taskova u Iteraciji 2** (5) i stranica detalja staze (T-2.8) čeka gotove komponente od C3 i C4.
4. **C3 ima najmanje taskova po broju**, ali WebSocket (T-1.8) i PDF (T-3.6) su tehnički najrizičniji delovi; T-1.8 blokira C1 (admin uživo) i C4 (storm).
5. **C2 nema zaseban proces** (podela rada to sama navodi kao prihvatljivo).
6. **Migracije su usko grlo:** svi pišu tabele u Iteracijama 1–2; pravilo jedne Alembic glave (P8) znači da se PR-ovi sa migracijama merge-uju jedan po jedan.
7. **Poslovi koje podela rada nije dodelila:** CI (dodeljen C4), branch protection (C1), seed podaci po modulima (svako za svoj modul, T-4.1–T-4.3), provera pokrivenosti (C1 koordinira).
