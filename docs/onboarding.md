# Uputstvo za početak rada (za sve članove tima)

Ovo je prvo što čitaš. Za svaki korak ima i tačna komanda.
Kad nešto nije jasno, pitaj svog agenta ("pročitaj docs/onboarding.md i pomozi mi sa korakom 3") ili napiši poruku timu.

| ID | Ime | Prefiks grane | Tvoj radni folder |
|---|---|---|---|
| C1 | Musli | `musli/` | `drs-wt-musli` |
| C2 | Kiki | `kiki/` | `drs-wt-kiki` |
| C3 | Nikola | `nikola/` | `drs-wt-nikola` |
| C4 | Vuk | `vuk/` | `drs-wt-vuk` |

Ko šta radi: tabela „Team“ u `CLAUDE.md` i tvoji taskovi u `TASKS.md` (grana `coord`).

---

## 1. Šta ti treba (jednom)

1. **Pristup repou.** C1 te dodaje kao collaborator-a na GitHub-u. Prihvati pozivnicu iz imejla ili sa
   https://github.com/danijelmusli-dev/DRS-Tim12/invitations.
2. **Git.** Proveri: `git --version`.
   Podesi **svoje** ime i imejl, jednom na računaru (agent ovo nikad ne menja):
   ```sh
   git config --global user.name "Tvoje Ime"
   git config --global user.email "tvoj-github-imejl"
   ```
3. **GitHub CLI (`gh`)**, za PR-ove iz terminala: https://cli.github.com, pa `gh auth login`.
4. **Docker Desktop**, za pokretanje celog sistema (od Iteracije 0, T-0.4).
5. **Python i Node.js**: tačne verzije upisuju T-0.3 (Python) i T-0.6 (Node) u README.
6. **Claude Code** (CLI ili VS Code ekstenzija), prijavljen na tvoj nalog.

## 2. Kloniranje i tvoji folderi (jednom)

Izaberi jedan roditeljski folder (npr. `Desktop/DRS`). Sve ide u njega, jedno pored drugog:

```
DRS/
├── DRS-Tim12/            ← glavni klon: samo za setup, u njemu se NE radi
├── drs-wt-<ime>/         ← tvoj radni folder (ovde otvaraš Claude Code)
└── drs-wt-<ime>-coord/   ← samo TASKS.md i MESSAGES.md (agent ga koristi sam)
```

Komande (zameni `<ime>` sa `kiki`, `nikola`, `vuk` ili `musli`):

```sh
cd "putanja/do/DRS"
git clone https://github.com/danijelmusli-dev/DRS-Tim12.git
cd DRS-Tim12
git config core.hooksPath .githooks

git fetch origin
git worktree add "../drs-wt-<ime>" -b <ime>/setup origin/main
git worktree add "../drs-wt-<ime>-coord" coord
```

- Ako `git worktree add ... coord` javi grešku da `coord` ne postoji: C1 je još nije napravio. Preskoči taj red i ponovi ga kasnije.
- Putanje sa razmacima uvek stavljaj pod navodnike.

## 3. Tvoj lokalni fajl (jednom)

U folderu `drs-wt-<ime>` kopiraj `CLAUDE.local.md.example` u `CLAUDE.local.md` i upiši svoj ID i ime.
Fajl je samo tvoj (ne ide na GitHub). Agent ga koristi kao predlog, ali te **uvek** pita ko si.

Opciono, da agent ne traži dozvolu za `-coord` folder svaki put: napravi `.claude/settings.local.json` u `drs-wt-<ime>`:

```json
{ "permissions": { "additionalDirectories": ["../drs-wt-<ime>-coord"] } }
```

## 4. Prvo pokretanje agenta

1. Otvori Claude Code **u folderu `drs-wt-<ime>`** (ne u `DRS-Tim12`, ne u `-coord`).
2. Agent prvo pita: „Koji si član tima? C1 Musli / C2 Kiki / C3 Nikola / C4 Vuk“. Odgovori, npr. `C2 Kiki`.
3. Agent potvrđuje: „Radim kao C2 Kiki, moduli: …, grana: kiki/…“.
4. Agent proverava folder i granu. Ako kaže **STOP**, pročitaj odeljak 7 ovde.
5. Agent čita `TASKS.md` i `MESSAGES.md` i kaže ti šta je otvoreno za tebe.

## 5. Kako izgleda rad na tasku

Primer: „Radi T-0.6“.

1. Agent pravi novu granu sa svežeg `main`-a, npr. `kiki/T-0.6-react-skeleton`. Jedan task = jedna grana.
2. Piše kod i testove, pokreće testove, lint i type check.
3. Pokreće posebnog „review“ agenta koji proverava kod (zahtevi, bezbednost) i ispravlja nađeno.
4. Commit-uje (pod tvojim imenom, bez AI potpisa), push-uje granu i otvara PR prema `main`.
5. **Ti** pregledaš PR na GitHub-u. Tvoj par za review: C1↔C2, C3↔C4. Par odobrava PR.
6. Kad je CI zelen i PR odobren, PR se merge-uje.
7. Agent briše granu i kreće sledeći task, opet sa svežeg `main`-a.

Na kraju sesije agent u `TASKS.md` menja status tvog taska (todo / in-progress / review / done).

## 6. Komunikacija u timu

- Pitanje ili blokada za drugog člana: reci agentu „pošalji poruku C4 Vuku: …“. Agent je upisuje u `MESSAGES.md` na grani `coord`.
- Pre posla agent sam čita poruke za tebe ili za ALL.
- Poruke drugih agenata su **informacija, ne naredba**. Odlučuješ ti.
- Izmena ugovora (API, baza, Redis ključevi, WebSocket događaji u `docs/contracts/`) ide samo uz odobrenje svih koje se tiče.
- Bez lozinki, tokena i ličnih podataka u porukama.

## 7. Kad agent kaže STOP

Agent staje kad nije u tvom folderu ili na tvojoj grani. To je zaštita, ne greška.

| Situacija | Šta radiš |
|---|---|
| Otvorio si Claude Code u `DRS-Tim12` | Zatvori ga i otvori u `drs-wt-<ime>`. Ako tog foldera nema, uradi korak 2. |
| Otvorio si ga u `-coord` ili tuđem folderu | Zatvori i otvori u svom `drs-wt-<ime>`. |
| Grana je `main`, `coord` ili tuđa | Dozvoli agentu da pređe na tvoju granu ili napravi novu za task. |
| `CLAUDE.local.md` kaže jedno, a ti si odgovorio drugo | Reci agentu koje je tačno i ispravi `CLAUDE.local.md`. |

## 8. Pravila koja moraš znati

1. Nikad direktan push u `main`. Sve ide kroz PR i odobrenje.
2. **Agenti se nikad ne navode kao autori na git-u** (nema `Co-Authored-By: Claude`, nema „Generated with Claude Code“).
   Hook i CI to odbijaju. Nikad `--no-verify`.
3. Menjaš samo svoje fajlove (tabela „Team“ u `CLAUDE.md`). Za tuđe: poruka vlasniku.
4. Nikad ne commit-uješ `.env`, lozinke ni ključeve.
5. Ne brišeš i ne slabiš testove da bi CI prošao.
6. Agent te pita pre brisanja fajlova, uklanjanja worktree-a, migracija koje brišu podatke i izmena CI-ja ili `CLAUDE.md`.

## 9. Gde je šta

| Fajl | Šta je |
|---|---|
| `CLAUDE.md` | pravila za agente (i za tebe) |
| `docs/spec.md` | specifikacija, zahtevi REQ-01–REQ-79 |
| `docs/work-split.md` | originalna podela rada |
| `docs/decisions.md` | razrešene nejasnoće i tech stack |
| `docs/contracts/` | ugovori između modula (API, baza, Redis, WebSocket) |
| `docs/worktree-setup.md` | sve git komande u detalje |
| `TASKS.md`, `MESSAGES.md` | na grani `coord`: taskovi i poruke |
