# DRS – Podela rada na projektu (varijanta C)

> Izvor: `DRS – Podela rada na projektu.pdf` (12 strana, datum dokumenta Nov 30, 2026).
> Ovaj fajl je verni prenos PDF-a i **izvor istine za VLASNIŠTVO** nad delovima koda. Tekst je preuzet doslovno, na srpskom.
> Dodato je samo: tabela mapiranja članova, tekstualni opis dijagrama i spajanje tabele interfejsa koja je u PDF-u prelomljena preko dve strane.
> Budući agenti čitaju ovaj fajl, ne PDF.

## Mapiranje članova (dodato)

PDF koristi oznake Č1–Č4 bez imena. Mapiranje po rednom broju:

| Oznaka u podeli | ID u timu | Ime | Prefiks grane | Worktree folder |
|---|---|---|---|---|
| Č1 | C1 | Musli | `musli/` | `../drs-wt-musli` |
| Č2 | C2 | Kiki | `kiki/` | `../drs-wt-kiki` |
| Č3 | C3 | Nikola | `nikola/` | `../drs-wt-nikola` |
| Č4 | C4 | Vuk | `vuk/` | `../drs-wt-vuk` |

> Napomena: ovaj fajl je verni prenos originala i namerno se ne menja.
> Gde se tim odlučio drugačije (grane, `docs/api.md` → `docs/contracts/`, ključ za storm dedupe, slike, invalidacija keša),
> važi `docs/decisions.md`. Redosled važenja: `docs/spec.md` > `docs/decisions.md` > ovaj fajl > `docs/contracts/`.

---

Platforma za razmenu planinarskih staza i uspona · Nov 30, 2026 · Danijel

## Princip podele

Rad je podeljen na četiri vertikalna modula: svaki član poseduje svoj modul od baze do UI-ja. Pored toga, svaka zajednička infrastruktura (imejl, WebSocket, PDF, upload, keš) pripada članu koji je najviše koristi. Ostali je samo pozivaju preko dogovorenog interfejsa.

Cilj je najmanji broj primopredaja. Svaki put kad jedna funkcionalnost pređe iz ruku u ruke, potreban je dogovor o interfejsu, nastaje čekanje i otvara se mesto gde integracija može da pukne.

| Funkcionalnost | Kolegin plan (ljudi uključeni) | Ova podela (ljudi uključeni) |
|---|---|---|
| Imejl autoru pri komentaru | 3 (Č2, Č4, Č1) | 2 (Č2 poziva Č1) |
| WebSocket događaji | 3 (Č4 server, Č1 handshake, Č3 obaveštenja) | 1 (Č3), ostali zovu `emit_*` |
| PDF izveštaj | 3–4 (Č1, Č3, Č4 + UI kod Č1) | 1 (Č3) |
| Prognoza na stranici staze | 2 (Č4 backend, Č2 widget) | 1 (Č4) |
| Upozorenje o nevremenu | 3 (Č4, Č3, Č2) | 2 (Č4 poziva Č3) |

Moduli i redosled funkcionalnosti preuzeti su iz kolegin dokumenta „Plan rada na projektu“ (`Plan_rada_DRS.pdf`). Menja se samo ko drži deljene delove i kako su organizovani folderi.

> Napomena (dodato): `Plan_rada_DRS.pdf` nije priložen u repou.

## Pregled podele

Svaki član ima jedan modul i jedan deljeni deo koji ostali koriste. Review parovi su Č1↔Č2 i Č3↔Č4, jer su to parovi koji najčešće pozivaju jedni druge.

| Član | Modul | Deljeni deo koji poseduje | Reviewer |
|---|---|---|---|
| Č1 | Identitet i administracija: registracija, login, uloge, profil, admin korisnici i zahtevi | Imejl (SMTP, RQ zadaci, šabloni) i upload slika | Č2 |
| Č2 | Staze i interakcije: CRUD staza, pretraga, ocene, komentari, omiljene, popularne staze, top autori | React kostur (router, API klijent, layout, zajedničke komponente) | Č1 |
| Č3 | Aktivnost: dnevnik i rekord, praćenje, notifikacije, profil autora, admin statistika i PDF | WebSocket (server, handshake, sobe, klijentski context) | Č4 |
| Č4 | Platforma i vreme: prognoza, keš prognoze, circuit breaker, storm worker, widget prognoze | Docker Compose, Redis konekcija, RQ worker, rad na više računara | Č3 |

### Dijagram „Svaki član poseduje jedan modul i jedan deljeni deo“ (tekstualni opis)

Čvorovi:

- **Č1 · Identitet i admin** – auth, uloge, profil, admin korisnici. Deljeno: imejl, upload slika.
- **Č2 · Staze i interakcije** – staze, ocene, komentari, omiljene. Deljeno: React kostur.
- **Č3 · Aktivnost i izveštaji** – dnevnik, praćenje, notifikacije, PDF. Deljeno: WebSocket.
- **Č4 · Platforma i prognoza** – prognoza, breaker, storm worker. Deljeno: Docker, Redis, RQ, LAN.

Ivice (strelica = ko koga poziva, od pozivaoca ka vlasniku funkcije):

- Č2 → Č1: `upload_image`, `enqueue_comment_email`
- Č1 → Č3: `emit_to_admins`
- Č3 → Č2: `get_top_authors`, `get_author_stats`
- Č2 → Č4: `invalidate_weather_cache`
- Č4 → Č3: `notify_followers`

moduli i pozivi između njih · strelica = ko koga poziva

Strelica ide od modula koji poziva ka modulu koji je vlasnik funkcije. Dekoratore Č1 i `get_redis` / `get_queue` Č4 koriste svi, pa nisu nacrtani.

---

## Č1 – Identitet i administracija

Č1 je jedini vlasnik toka prijave i provere prava pristupa. Svi ostali moduli koriste njegov dekorator i nikad ne čitaju JWT sami.

**Backend**

- Registracija sa svim poljima iz specifikacije (ime, prezime, email, datum rođenja, pol, država, ulica, broj) i lozinkom; heširanje lozinke (bcrypt ili argon2); validacija na serveru (Marshmallow).
- Login sa JWT-om (Flask-JWT-Extended). JWT nosi samo id korisnika i `jti`; uloga se pri svakom zahtevu čita iz baze, pa odobrena uloga autora važi odmah.
- Blokada posle 3 neuspešne prijave na 15 minuta i odjava stavljanjem tokena na crnu listu u Redis-u.
- Dekoratori `@login_required` i `@role_required("author" | "admin")` koje koriste svi moduli.
- Profil: pregled i izmena svih podataka, slika profila.
- Zahtev za ulogu autora; admin: lista korisnika, brisanje naloga, odobravanje ili odbijanje zahteva (razlog obavezan kod odbijanja).

**Deljeni delovi**

- **Imejl:** SMTP konfiguracija, RQ zadaci `send_role_decision_email` i `send_comment_email`, šabloni poruka. Č2 samo poziva `enqueue_comment_email(comment_id)`.
- **Upload slika:** jedan servis za sve četiri slike (avatar, staza, komentar, dnevnik): provera tipa i veličine (JPEG/PNG/WebP, do 5 MB), čuvanje na Cloudinary-ju, vraća URL.

**Frontend**

- `AuthContext` (token, trenutni korisnik), `ProtectedRoute` i `RoleRoute`.
- Stranice: registracija, prijava, profil sa izmenom i slikom, dugme „Zatraži ulogu autora“.
- Admin: lista korisnika sa brisanjem, lista zahteva koja se osvežava uživo (preko Č3 WebSocket-a), dijalog za odluku sa razlogom.

**Redis ključevi:** `auth:fail:{email}` (brojač, TTL 15 min), `auth:lock:{email}` (blokada, TTL 15 min), `auth:blacklist:{jti}` (TTL = preostalo trajanje tokena).

**Koristi od drugih:** Č3 `emit_to_admins` i `emit_to_user` za događaje o zahtevima; Č4 `get_redis()` i `get_queue()`.

---

## Č2 – Staze i interakcije

Č2 poseduje sve što se dešava nad samom stazom, uključujući oba keša čiji podaci nastaju u njegovom modulu (popularne staze i top autori).

**Backend**

- Modeli staze, deonica (koraci rute) i oznaka (spojna tabela, ne slobodan tekst).
- CRUD staze sa svim poljima iz specifikacije; koordinate vrha obavezne i u geografskom opsegu; izmenu i brisanje sme samo autor koji je stazu objavio.
- Lista staza sa pretragom, filterima (masiv, težina, tip) i paginacijom.
- Ocene 1–5 (jedna po korisniku po stazi, ponovna ocena je izmena), komentari (naslov, tekst, opciona slika), omiljene staze i lista „Moje omiljene“.
- Posle sačuvanog komentara poziva `enqueue_comment_email(comment_id)` (Č1).
- Pri izmeni koordinata vrha poziva `invalidate_weather_cache(lat, lon)` (Č4) za staru i novu lokaciju.
- Popularne staze: upit, keš i invalidacija pri promeni omiljenih, izmeni ili brisanju staze.
- Top autori: `get_top_authors(limit)` (prosečna ocena svih staza autora), keš i invalidacija pri novoj oceni i brisanju staze. Istu funkciju koriste PDF (Č3) i profil autora.
- `get_author_stats(author_id)`: broj staza, prosečna ocena, lista staza, za stranicu profila autora (Č3).

**Deljeni deo: React kostur**

- Vite projekat, router, layout, Axios instanca sa JWT interceptorom i centralnim rukovanjem greškama, zajedničke komponente (forma, modal, paginacija, prikaz greške).
- Mora postojati pre nego što ostali počnu da prave ekrane.

**Frontend**

- Lista staza sa filterima, stranica detalja, forma za kreiranje i izmenu staze, ocena zvezdicama, komentari, stranica omiljenih, lista popularnih.
- Stranica detalja staze je mesto spajanja: Č2 na nju postavlja `<TrailLogs>` i `<FollowButton>` (Č3) i `<WeatherWidget>` (Č4) kao gotove komponente.

**Redis ključevi:** `cache:trails:popular` (TTL 5 min), `cache:authors:top` (TTL 10 min).

---

## Č3 – Aktivnost, obaveštenja i izveštaji

Č3 poseduje sve što korisnik radi posle pregleda staze i sav real-time saobraćaj. Jedina ulazna tačka za obaveštenja u sistemu je njegova funkcija `notify_followers`.

**Backend**

- Dnevnik prelazaka: datum, vreme prelaska (čuva se u minutima), pređena distanca, vremenski uslovi (enum), opciona slika; korisnik vidi, menja i briše samo svoje zapise.
- Lista prelazaka na stazi i rekord staze: najbrži prelazak među svim korisnicima, računa se iz zapisa (ne čuva se posebno).
- Praćenje staze (prati / ne prati) i lista praćenih.
- Notifikacije: tabela sa `event_key` i `UNIQUE(user_id, event_key)` (isto upozorenje se ne upisuje dvaput), endpointi za listu, „pročitano“ i „sve pročitano“.
- `create_notification(...)` i `notify_followers(trail_id, ...)`: upis u bazu za sve pratioce, pa emitovanje onima koji su prijavljeni. Offline pratilac vidi obaveštenje pri sledećoj prijavi.
- Novi prelazak automatski poziva `notify_followers` za tu stazu.
- Profil autora: osnovni podaci, datum pridruživanja, podaci iz `get_author_stats` (Č2) i najviši osvojeni vrh iz dnevnika.
- Admin statistika (broj korisnika po ulozi, broj staza) i PDF izveštaj: prikupljanje podataka (top 5 autora preko `get_top_authors(5)`, najposećeniji masiv, ukupan broj prelazaka), RQ zadatak koji generiše PDF (ReportLab + font sa č, ć, š, đ, ž), tabela `reports`, status i preuzimanje.

**Deljeni deo: WebSocket**

- Flask-SocketIO sa Redis `message_queue`, da workeri (RQ, storm) mogu da emituju događaje.
- Handshake proverava JWT i crnu listu preko funkcije iz Č1 modula.
- Sobe `user:{id}`, `admins`, `trail:{id}`; pomoćne funkcije `emit_to_user`, `emit_to_admins`, `emit_to_trail`.
- Na klijentu: `SocketContext` (veza, ponovno povezivanje, pretplate) i toast obaveštenja.

**Frontend**

- Komponente `<TrailLogs>` (lista, rekord, forma za unos) i `<FollowButton>`, stranica „Moji prelasci“, zvonce sa listom obaveštenja, stranica profila autora, admin stranica statistike i PDF izveštaja.

---

## Č4 – Platforma i vremenska prognoza

Č4 poseduje sve što sistem čini sistemom (kontejnere, Redis, red zadataka, mrežu) i celu vremensku prognozu od API poziva do widgeta. Zadatke u redu ne piše on, nego vlasnici modula; on obezbeđuje da se izvršavaju.

**Deljeni deo: platforma**

- Docker Compose sa svim servisima: `client` (nginx sa statičkim build-om), `engine` (Gunicorn, jedan gevent worker zbog Socket.IO), `postgres`, `redis`, `worker` (RQ), `storm-worker`.
- Flask app factory, `config.py`, `.env.example`; tajne samo u env promenljivim.
- `get_redis()` i konvencija prefiksa ključeva (`auth:`, `cache:`, `weather:`, `storm:`); spisak svih ključeva u `docs/redis-keys.md`.
- `get_queue()` i RQ worker kontejner sa retry i timeout podešavanjima.
- Rad na više računara: Engine na `0.0.0.0`, adrese API-ja i Socket-a u runtime `config.js` klijenta, CORS, firewall, uputstvo u README-u.
- Skripta za seed koja poziva seed funkcije svih modula.

**Modul: prognoza**

- Klijent za Open-Meteo sa timeout-om; samo Engine zove API.
- `get_weather(lat, lon)` vraća `{status: ok | stale | unavailable, current, daily[3], fetched_at}`.
- Keš: koordinate zaokružene na 2 decimale, sveži zapis 30 min, rezervna kopija 6 h; `invalidate_weather_cache(lat, lon)` za izmenu koordinata vrha.
- Circuit breaker sa tri stanja (zatvoren, otvoren, poluotvoren) i stanjem u Redis-u, zajedničkim za Engine i storm worker.
- Endpoint `GET /trails/{id}/weather`; pad API-ja ne sme da obori ostatak stranice staze.
- Storm worker: na 30 min uzima staze sa bar jednim pratiocem, grupiše ih po koordinatama, poredi prognozu za 24 h sa pragovima iz konfiguracije, sprečava ponavljanje ključem sa TTL-om i poziva `notify_followers` (Č3).

**Frontend**

- `<WeatherWidget trailId>`: trenutni uslovi, prognoza za 3 dana i stanja „podaci možda nisu aktuelni“ i „prognoza trenutno nije dostupna“.

**Redis ključevi:** `weather:current:{lat}:{lon}`, `weather:stale:{lat}:{lon}`, `weather:breaker:*`, `storm:sent:{lat}:{lon}:{događaj}`, `storm:scheduler:lock`.

---

## Interfejsi između modula

Moduli komuniciraju samo preko ovih funkcija i komponenti. Potpisi se upisuju u `docs/api.md` pre početka rada. Vlasnik odmah pravi privremenu verziju (stub) koja samo loguje ili vraća prazan rezultat, da niko ne čeka na pravu implementaciju.

> Napomena (dodato): u PDF-u je tabela prelomljena preko strana 7 i 8; ovde je spojena u jednu.

| Interfejs | Vlasnik | Ko poziva | Šta radi |
|---|---|---|---|
| `@login_required`, `@role_required(role)` | Č1 | svi | Provera tokena, crne liste i uloge iz baze |
| `verify_socket_token(token)` | Č1 | Č3 | Ista provera za WebSocket handshake |
| `upload_image(file) -> url` | Č1 | Č2, Č3 | Validacija i čuvanje slike |
| `enqueue_comment_email(comment_id)` | Č1 | Č2 | Stavlja imejl autoru staze u red |
| `get_top_authors(limit)` | Č2 | Č3 (PDF) | Top autori po prosečnoj oceni, keširano |
| `get_author_stats(author_id)` | Č2 | Č3 (profil autora) | Broj staza, prosečna ocena, lista staza |
| `emit_to_user`, `emit_to_admins`, `emit_to_trail` | Č3 | Č1, Č4 | Slanje WebSocket događaja |
| `notify_followers(trail_id, type, message, event_key)` | Č3 | Č3, Č4 | Upis obaveštenja u bazu + emitovanje |
| `get_followed_trails()` | Č3 | Č4 (storm worker) | Staze sa bar jednim pratiocem i koordinatama vrha |
| `get_redis()`, `get_queue()` | Č4 | svi | Redis konekcija i RQ red |
| `get_weather(lat, lon)`, `invalidate_weather_cache(lat, lon)` | Č4 | Č2 | Prognoza i brisanje keša pri izmeni vrha |
| `<TrailLogs>`, `<FollowButton>`, `<WeatherWidget>` | Č3, Č3, Č4 | Č2 (stranica staze) | Gotove komponente za detalj staze |

---

## Struktura foldera po vlasniku

Kod se organizuje po funkcionalnosti, ne po tipu fajla. U kolegin planu svi pišu u iste foldere (`models/`, `services/`, `blueprints/`), pa se stalno sudaraju u Git-u. Ovde svaki član radi u svojim folderima, a zajedničke fajlove menja samo vlasnik.

```
drs-planinarenje/
├── docker-compose.yml, .env.example, README.md      Č4
├── docs/  (api.md, redis-keys.md, erd)               svi, svako svoj deo
├── scripts/seed.py                                   Č4 (poziva seed svakog modula)
├── engine/
│   ├── app/
│   │   ├── __init__.py, config.py, extensions.py     Č4 (ostali dodaju 1 liniju za svoj blueprint)
│   │   ├── common/        format odgovora, greške, paginacija    Č4
│   │   ├── infra/         redis.py, queue.py                     Č4
│   │   ├── auth/          routes, services, decorators           Č1
│   │   ├── users/         profil, admin korisnici i zahtevi      Č1
│   │   ├── email/         tasks.py, templates/                   Č1
│   │   ├── uploads/       service.py                             Č1
│   │   ├── trails/        staze, deonice, oznake, keš            Č2
│   │   ├── social/        ocene, komentari, omiljene, top autori Č2
│   │   ├── activity/      dnevnik, rekord, praćenje              Č3
│   │   ├── notifications/ model, servis, rute                    Č3
│   │   ├── realtime/      Socket.IO, sobe, emit_*                Č3
│   │   ├── reports/       statistika, PDF zadatak, font          Č3
│   │   └── weather/       client, cache, breaker, rute           Č4
│   ├── workers/       rq_worker.py, storm_worker.py              Č4
│   ├── migrations/    jedna osoba istovremeno                    svi
│   └── tests/         po jedan folder po modulu                  vlasnik modula
└── client/src/
    ├── app/           main, router, layout, api klijent          Č2
    ├── shared/        zajedničke komponente                      Č2 (ostali predlažu kroz PR)
    ├── features/auth, profile, admin-users                       Č1
    ├── features/trails, social                                   Č2
    ├── features/activity, notifications, author, reports         Č3
    ├── realtime/      SocketContext                              Č3
    └── features/weather                                          Č4
```

> Napomena (dodato): koren repoa je `DRS-Tim12/`; `drs-planinarenje/` u originalu označava koren projekta.

Svaki backend modul ima isti raspored fajlova: `models.py`, `schemas.py`, `services.py`, `routes.py`. Rute samo primaju zahtev i zovu servis; logika i pristup bazi su u servisu, pa ih drugi moduli pozivaju bez HTTP-a.

---

## Tokovi koji prelaze granicu modula

Samo pet funkcionalnosti uključuje dva člana, a nijedna tri. Sve ostalo radi jedan vlasnik od početka do kraja.

| Funkcionalnost | Ko učestvuje | Kako |
|---|---|---|
| Zahtev za autora uživo kod admina | Č1 + Č3 | Č1 sačuva zahtev i pozove `emit_to_admins`; posle odluke zove `emit_to_user` i stavlja imejl u red |
| Komentar i imejl autoru staze | Č2 + Č1 | Č2 sačuva komentar i pozove `enqueue_comment_email`; ako se komentator i autor poklapaju, imejl se ne šalje |
| Izmena koordinata vrha | Č2 + Č4 | Č2 posle izmene pozove `invalidate_weather_cache` za staru i novu lokaciju |
| Upozorenje o nevremenu | Č4 + Č3 | Č4 otkrije nevreme i pozove `notify_followers`; Č3 upisuje i emituje |
| PDF i profil autora | Č3 + Č2 | Č3 čita `get_top_authors` i `get_author_stats`; sve ostalo radi sam |

Funkcionalnosti sa jednim vlasnikom: prijava i odjava (Č1), CRUD staza, ocene, omiljene, popularne staze (Č2), dnevnik, rekord, praćenje i obaveštenje o novom prelasku (Č3), prognoza sa kešom i breaker-om, Docker i više računara (Č4).

---

## Pokrivenost stavki ocenjivanja

Svaka bodovana stavka ima bar jednog jasnog nosioca, a Redis i procesi su namerno raspoređeni na više članova, pa svako na odbrani može da ih objasni na svom primeru.

| Stavka (poeni) | Č1 | Č2 | Č3 | Č4 |
|---|---|---|---|---|
| Flask aplikacija + baza (51) | auth, korisnici, admin | staze, ocene, komentari, omiljene | dnevnik, praćenje, notifikacije, PDF | prognoza, storm |
| Zaseban UI (10) | auth, profil, admin | kostur, staze | dnevnik, zvonce, profil autora, izveštaji | widget prognoze |
| Redis keš (14) | blokada prijave, crna lista | popularne staze, top autori, invalidacija | message queue za WebSocket | keš prognoze, breaker, sprečavanje duplih upozorenja |
| Procesi (5) | imejl | – | PDF | storm worker |
| Docker (10) | – | – | – | ceo Compose |
| Više računara (5) | – | – | – | mreža, CORS, runtime config |

Č2 nema zaseban proces. To je u redu: procesi nose 5 poena, a Č2 nosi najveći deo funkcionalnosti iz stavke od 51 poena.

---

## Izmene u odnosu na kolegin plan

Veći deo kolegin plana ostaje: format API odgovora, statusni kodovi, pravila brisanja (ON DELETE), tabela Redis ključeva, RQ retry pravila, PDF u bazi, uloga iz baze, `event_key` za notifikacije, seed podaci i katalog testova. Menja se sledeće.

| Izmena | Razlog |
|---|---|
| Imejl ceo kod Č1, WebSocket ceo kod Č3, PDF ceo kod Č3 | Svaka od ovih funkcionalnosti je bila podeljena na 3 osobe |
| Top autori kod Č2 umesto Č1 | Keš zavisi od ocena koje su kod Č2, pa vlasnik keša i invalidacije postaje ista osoba |
| Upload slika kod Č1, widget prognoze kod Č4 | Rasterećuje Č2; Č4 dobija i frontend deo za odbranu *(u PDF-u: „Rasťrećuje“, ispravljena slovna greška)* |
| Č1 više ne piše testove za breaker | Veštački zadatak; breaker testira njegov vlasnik, a review radi Č3 |
| Folderi po funkcionalnosti umesto po tipu | Manje sudara u Git-u, jasno vlasništvo |
| Gevent umesto eventlet | Zvanična Flask-SocketIO dokumentacija navodi da eventlet više nije aktivno održavan i preporučuje gevent |
| Rekord = najbrži prelazak staze među svim korisnicima | Specifikacija traži rekord na stranici staze; lični rekord je opcioni dodatak |

**Odloženo dok obavezni deo ne radi:** blokada po IP adresi, Lua skripte, AOF za Redis, backup/restore skripte, Playwright testovi, secret scan. Specifikacija ih ne traži; vredni su tek kad sve bodovano radi.

---

## Pravila saradnje

Najveći rizik ove podele je čekanje na deljene delove, pa se oni isporučuju prvi, makar kao stub.

1. **Zajednički start:** Č4 podiže Compose i Flask app factory, Č2 React kostur i API klijent; svi zajedno crtaju ERD (svako svoje tabele) i upisuju potpise interfejsa u `docs/api.md`.
2. **Deljeni delovi prvo:** Č1 dekoratore i upload, Č3 `emit_*` i `notify_followers`, Č4 `get_redis`, `get_queue` i `get_weather`. Dok prava verzija nije gotova, postoji stub sa istim potpisom.
3. **Git:** grane `main`, `develop`, `feature/<modul>-<opis>`; svaki PR pregleda reviewer iz para (Č1↔Č2, Č3↔Č4); PR mora da prođe `docker compose up --build`.
4. **Migracije:** samo jedna osoba istovremeno pravi migraciju; pre toga povući `develop`.
5. **Redis ključevi:** svaki novi ključ se upisuje u `docs/redis-keys.md` sa vlasnikom, TTL-om i pravilom invalidacije.
6. **Zajednički fajlovi** (`__init__.py`, `config.py`, `app/router`, `shared/`) menja samo njihov vlasnik; ostali traže izmenu kroz PR ili poruku.
7. **Odbrana:** svaki član objašnjava svoj modul i svoj deljeni deo.

Izvor za izbor gevent-a: Flask-SocketIO dokumentacija.
