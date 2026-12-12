# Specifikacija: Platforma za razmenu planinarskih staza i uspona

> Izvor: `DRS_Specifikacija_A.pdf` (Distribuirani računarski sistemi 2026/2027, 7 strana).
> Ovaj fajl je verni prenos PDF-a i **izvor istine za ZAHTEVE**. Tekst je preuzet doslovno, na srpskom.
> Dodato je samo numerisanje zahteva (`REQ-xx`) i tekstualni opis slike 1.
> Vrednosti označene sa „npr.“ su primeri iz specifikacije, ne fiksne vrednosti.
> Zahtevi označeni `[opciono]` nisu obavezni.
> Budući agenti čitaju ovaj fajl, ne PDF. Ne menjati sadržaj zahteva bez odluke tima.

---

## Arhitektura sistema

Potrebno je implementirati platformu koja simulira osnovne funkcionalnosti platforme za razmenu
planinarskih staza i iskustava. Sistem se sastoji od četiri komponente (slika 1):

1. Korisnički interfejs (Client)
2. Servis za obradu zahteva i podataka (Engine)
3. Baza podataka (Database)
4. Keš baza podataka (Redis)

- **REQ-01** Sistem se sastoji od četiri komponente: Client, Engine, Database, Redis.

### Slika 1 (tekstualni opis)

Naslov slike: **„Klijent komunicira samo sa Engine-om; Engine jedini pristupa bazi, Redis-u i vremenskom API-ju“**.
Podnaslov: „Svaka komponenta radi u zasebnom Docker kontejneru (vremenski API je spoljni javni servis)“.

| Komponenta | Opis na slici |
|---|---|
| CLIENT | React ili Angular, korisnički interfejs |
| ENGINE | Python Flask, obrada zahteva i događaja |
| DATABASE | PostgreSQL ili MySQL, trajni podaci (ORM) |
| REDIS | in-memory key-value baza; keš, blokade, crna lista, CB |
| WEATHER API | javni vremenski servis; prognoza za najvišu tačku |

Veze (strelice):

- CLIENT ↔ ENGINE: **REST API** (dvosmerno)
- CLIENT ↔ ENGINE: **WebSocket** (dvosmerno)
- ENGINE → DATABASE: **CRUD**
- ENGINE ↔ REDIS: **keš**
- ENGINE ↔ WEATHER API: **HTTP + circuit breaker**

Slika 1 · arhitektura sistema, 4 komponente i spoljni vremenski API

Klijent šalje REST zahteve i prima real-time događaje preko WebSocket-a; Engine koristi bazu za
CRUD operacije, Redis za keš i bezbednosne podatke, a javni vremenski API za prognozu (spoljni
servis, nije komponenta sistema).

- **REQ-02** Klijent komunicira samo sa Engine-om; Engine jedini pristupa bazi, Redis-u i vremenskom API-ju.
- **REQ-03** Svaka komponenta radi u zasebnom Docker kontejneru (vremenski API je spoljni javni servis).

---

## Komponente sistema

### 1. Client

Korisnički interfejs je React ili Angular veb aplikacija koja ostvaruje komunikaciju sa Engine servisom
putem REST API poziva, a za potrebe real-time funkcionalnosti koristi WebSocket.

- **REQ-04** Client je React ili Angular veb aplikacija; sa Engine-om komunicira putem REST API poziva, a za real-time funkcionalnosti koristi WebSocket.

### 2. Engine

Python Flask aplikacija služi za opsluživanje klijenta i direktnu komunikaciju sa bazom podataka.
Zadužena je za obradu svih REST API zahteva koje klijent šalje, kao i za emitovanje real-time
događaja. Takođe preuzima prognozu sa javnog vremenskog API-ja (videti „Uslovi na vrhu“).

- **REQ-05** Engine je Python Flask aplikacija: opslužuje klijenta, direktno komunicira sa bazom, obrađuje sve REST API zahteve, emituje real-time događaje i preuzima prognozu sa javnog vremenskog API-ja.

### 3. Database

Baza podataka je centralna komponenta zadužena za čuvanje svih podataka u sistemu. U okviru
projekta potrebno je koristiti relacionu (SQL) bazu podataka, npr. PostgreSQL ili MySQL.

- **REQ-06** Svi podaci se čuvaju u relacionoj (SQL) bazi podataka, npr. PostgreSQL ili MySQL.

### 4. Keš baza podataka

Redis (Remote Dictionary Server) je in-memory key-value baza podataka koja se koristi kao keš baza
podataka. Čuva često korišćene podatke u RAM-u radi brzog pristupa. Pored keširanja, koristi se i za
praćenje neuspešnih prijava (detalji u nastavku).

- **REQ-07** Redis se koristi kao keš baza (često korišćeni podaci u RAM-u) i za praćenje neuspešnih prijava.

---

## Specifikacija zadatka

### Autentifikacija

Korisnik se na platformu prijavljuje unošenjem kredencijala:

- Email
- Lozinka

Neophodno je implementirati autentifikaciju zasnovanu na JWT (JSON Web Token). U keš bazi
podataka pratiti neuspešne pokušaje prijave (pogrešan imejl ili lozinka) i ukoliko korisnik ima tri
neuspešna pokušaja privremeno mu blokirati pristup, npr. na 15 minuta (ključ sa TTL-om u Redis-u).

Omogućiti korisniku odjavu sa sistema (npr. stavljanjem tokena na crnu listu u Redis-u do njegovog
isteka).

- **REQ-08** Prijava unošenjem kredencijala: email i lozinka.
- **REQ-09** Autentifikacija zasnovana na JWT (JSON Web Token).
- **REQ-10** U Redis-u se prate neuspešni pokušaji prijave (pogrešan imejl ili lozinka); posle tri neuspešna pokušaja pristup se privremeno blokira, npr. na 15 minuta (ključ sa TTL-om u Redis-u).
- **REQ-11** Korisnik može da se odjavi sa sistema (npr. stavljanjem tokena na crnu listu u Redis-u do njegovog isteka).

### Upravljanje korisnicima

Novi korisnički nalog se kreira prilikom registracije korisnika na platformu, pri čemu se unose:

- Ime
- Prezime
- Email
- Datum rođenja
- Pol
- Država
- Ulica
- Broj

Novom korisniku nakon otvaranja korisničkog naloga dodeljuje se uloga planinar (čitalac). Korisnik
koji želi da postavlja nove planinarske staze na platformu mora da bude verifikovan kao autor,
odnosno treba da pošalje zahtev administratoru kako bi mu se dodelila ta uloga.

Administrator može da izlista sve korisnike platforme, briše korisničke naloge i odobrava ili odbija
zahteve za promenu uloge u ulogu autora. Kada administrator donese odluku o promeni uloge,
korisniku koji je poslao taj zahtev stiže obaveštenje u vidu imejl poruke. Ukoliko je zahtev odbijen,
potrebno je napisati razlog odbijanja. Omogućiti da administrator zahteve vidi u realnom vremenu
upotrebom WebSocket-a.

Korisnik, bilo da je planinar ili autor, može da izmeni sve podatke o svom korisničkom profilu, kao i
da doda sliku za svoj korisnički profil.

- **REQ-12** Registracija kreira nalog sa poljima: ime, prezime, email, datum rođenja, pol, država, ulica, broj.
- **REQ-13** Novom korisniku se dodeljuje uloga planinar (čitalac).
- **REQ-14** Korisnik koji želi da postavlja staze šalje administratoru zahtev za dodelu uloge autor.
- **REQ-15** Administrator može da izlista sve korisnike platforme.
- **REQ-16** Administrator može da briše korisničke naloge.
- **REQ-17** Administrator odobrava ili odbija zahteve za promenu uloge u autora; kod odbijanja je potrebno napisati razlog odbijanja.
- **REQ-18** Kada administrator donese odluku, korisniku koji je poslao zahtev stiže obaveštenje imejl porukom.
- **REQ-19** Administrator vidi zahteve u realnom vremenu upotrebom WebSocket-a.
- **REQ-20** Korisnik (planinar ili autor) može da izmeni sve podatke o svom korisničkom profilu.
- **REQ-21** Korisnik (planinar ili autor) može da doda sliku za svoj korisnički profil.

### Upravljanje planinarskim stazama

Novu stazu na platformu može da postavi korisnik sa ulogom autor, pri čemu unosi sledeće podatke:

- Naziv staze (npr. „Stara planina – uspon na Midžor sa Babinog zuba“)
- Planinski masiv (Stara planina, Kopaonik, Tara, Zlatibor...)
- Tip staze (kružna, jednosmerna, uspon na vrh, grebenska, staza uz reku...)
- Dužina staze (km) i ukupan uspon (m)
- Najviša tačka staze (nadmorska visina u m)
- Koordinate najviše tačke staze (geografska širina i dužina), obavezna polja potrebna za prognozu
- Preporučena sezona i doba dana za polazak
- Procenjeno trajanje
- Težina staze (laka, srednja, zahtevna)
- Preporučena veličina grupe
- Potrebna oprema
- Opis rute po deonicama (koraci)
- Slika staze
- Dodatne oznake (markirana staza, izvor vode na stazi, planinarski dom na stazi, pogodno za decu, dozvoljeni kućni ljubimci)

Stazu može da izmeni ili obriše isključivo korisnik koji je autor staze, odnosno korisnik koji ju je
objavio na platformi.

Ostali korisnici mogu da ocene stazu ocenom na skali od jedan do pet, da je dodaju u listu omiljenih i
da ostave komentar.

- **REQ-22** Novu stazu može da postavi samo korisnik sa ulogom autor.
- **REQ-23** Staza sadrži polja: naziv; planinski masiv; tip staze; dužina (km) i ukupan uspon (m); najviša tačka (nadmorska visina u m); preporučena sezona i doba dana za polazak; procenjeno trajanje; težina (laka, srednja, zahtevna); preporučena veličina grupe; potrebna oprema; opis rute po deonicama (koraci); slika staze; dodatne oznake (markirana staza, izvor vode na stazi, planinarski dom na stazi, pogodno za decu, dozvoljeni kućni ljubimci).
- **REQ-24** Koordinate najviše tačke staze (geografska širina i dužina) su obavezna polja potrebna za prognozu.
- **REQ-25** Stazu može da izmeni ili obriše isključivo korisnik koji ju je objavio (autor staze).
- **REQ-26** Ostali korisnici mogu da ocene stazu ocenom na skali od jedan do pet.
- **REQ-27** Ostali korisnici mogu da dodaju stazu u listu omiljenih i da ostave komentar (detalji u REQ-32, REQ-52).

### Dnevnik prelazaka

Uz svaku stazu korisnik, bilo da je autor ili planinar, može da zabeleži prelazak staze, pri čemu unosi:

- Datum prelaska
- Vreme prelaska (sati i minuti)
- Pređena distanca (km)
- Vremenski uslovi (sunčano, oblačno, kiša, sneg, magla)
- Slika sa staze (opciono)

Korisnik može da vidi, izmeni i obriše svoje zapise. Na stranici staze prikazuje se lista prelazaka te
staze, kao i rekordni (najbrži) prelazak na njoj.

- **REQ-28** Korisnik (autor ili planinar) može da zabeleži prelazak staze sa poljima: datum prelaska, vreme prelaska (sati i minuti), pređena distanca (km), vremenski uslovi (sunčano, oblačno, kiša, sneg, magla), slika sa staze (opciono).
- **REQ-29** Korisnik može da vidi, izmeni i obriše svoje zapise prelazaka.
- **REQ-30** Na stranici staze prikazuje se lista prelazaka te staze.
- **REQ-31** Na stranici staze prikazuje se rekordni (najbrži) prelazak na njoj.

### Omiljene staze i praćenje

Korisniku treba omogućiti dodavanje staza u listu omiljenih.

Korisnik može i da prati stazu. Svaki korisnik koji prati stazu dobija obaveštenje u realnom vremenu
(WebSocket) kada neko zabeleži novi prelazak te staze.

- **REQ-32** Korisnik može da dodaje staze u listu omiljenih.
- **REQ-33** Korisnik može da prati stazu.
- **REQ-34** Svaki korisnik koji prati stazu dobija obaveštenje u realnom vremenu (WebSocket) kada neko zabeleži novi prelazak te staze.

### Uslovi na vrhu

Na stranici svake staze prikazuju se vremenski uslovi za najvišu tačku staze: trenutna temperatura,
vetar, padavine i vidljivost, kao i prognoza za naredna tri dana. Podaci se preuzimaju sa javnog
vremenskog API-ja (npr. Open-Meteo) na osnovu koordinata najviše tačke staze koje autor unosi
prilikom postavljanja staze. API poziva isključivo Engine, nikada klijent.

- **REQ-35** Na stranici svake staze prikazuju se vremenski uslovi za najvišu tačku staze: trenutna temperatura, vetar, padavine i vidljivost, kao i prognoza za naredna tri dana.
- **REQ-36** Podaci se preuzimaju sa javnog vremenskog API-ja (npr. Open-Meteo) na osnovu koordinata najviše tačke staze.
- **REQ-37** Vremenski API poziva isključivo Engine, nikada klijent.

#### Keširanje prognoze

Prognoza se kešira u Redis-u (npr. TTL 30 minuta). Ključ čine koordinate zaokružene na dve decimale,
tako da staze sa istim vrhom dele jedan keš zapis. Pored toga se čuva i rezervna kopija sa dužim TTL-om
(npr. 6 sati), koja se koristi kada API nije dostupan.

- **REQ-38** Prognoza se kešira u Redis-u (npr. TTL 30 minuta); ključ čine koordinate zaokružene na dve decimale, tako da staze sa istim vrhom dele jedan keš zapis.
- **REQ-39** Čuva se i rezervna kopija prognoze sa dužim TTL-om (npr. 6 sati), koja se koristi kada API nije dostupan.

#### Circuit breaker

Poziv ka vremenskom API-ju mora da ima timeout i da bude zaštićen circuit breaker-om sa tri stanja:

- **zatvoren** – pozivi idu ka API-ju, a uzastopne greške i timeout-i se broje;
- **otvoren** – nakon praga grešaka (npr. 5) pozivi ka API-ju se obustavljaju na kratko (npr. 60
  sekundi); Engine u tom periodu odmah vraća rezervnu kopiju iz keša uz oznaku da podaci
  možda nisu aktuelni, ili poruku da prognoza trenutno nije dostupna ako kopije nema;
- **poluotvoren** – nakon pauze propušta se jedan probni poziv; ako uspe, breaker se zatvara, a
  ako ne uspe, ponovo se otvara.

Stanje breaker-a čuva se u Redis-u (ključ sa TTL-om) kako bi bilo zajedničko za sve worker procese.
Nedostupnost vremenskog API-ja ne sme da utiče na ostatak stranice staze.

- **REQ-40** Poziv ka vremenskom API-ju mora da ima timeout.
- **REQ-41** Poziv je zaštićen circuit breaker-om sa tri stanja: zatvoren (pozivi idu ka API-ju, uzastopne greške i timeout-i se broje); otvoren (nakon praga grešaka, npr. 5, pozivi se obustavljaju na kratko, npr. 60 sekundi); poluotvoren (nakon pauze propušta se jedan probni poziv; ako uspe breaker se zatvara, ako ne uspe ponovo se otvara).
- **REQ-42** Dok je breaker otvoren, Engine odmah vraća rezervnu kopiju iz keša uz oznaku da podaci možda nisu aktuelni, ili poruku da prognoza trenutno nije dostupna ako kopije nema.
- **REQ-43** Stanje breaker-a čuva se u Redis-u (ključ sa TTL-om) kako bi bilo zajedničko za sve worker procese.
- **REQ-44** Nedostupnost vremenskog API-ja ne sme da utiče na ostatak stranice staze.

#### Upozorenje o nevremenu

Zaseban proces (worker) periodično (npr. na svakih 30 minuta) proverava prognozu za najviše tačke
staza koje imaju bar jednog pratioca. Ako se za naredna 24 sata najavi nevreme (npr. grmljavina,
vetar iznad zadatog praga ili obilne padavine), svi korisnici koji prate tu stazu dobijaju upozorenje u
realnom vremenu (WebSocket) sa nazivom staze i vrstom najavljenog nevremena. Pragovi (npr.
vetar iznad 60 km/h) zadaju se u konfiguraciji i isti su za sve staze. Upozorenje se čuva i u bazi i
prikazuje u listi obaveštenja, kako bi ga pratilac koji u tom trenutku nije prijavljen video pri sledećem
ulasku. Ako API nije dostupan, provera preskače taj ciklus. Da se upozorenje ne bi ponavljalo, za istu
stazu i isti događaj šalje se samo jednom (ključ sa TTL-om u Redis-u). Provera koristi isti keš i isti
circuit breaker kao i prikaz prognoze. Ovaj odeljak se boduje u okviru stavki o kešu i procesima.

- **REQ-45** Zaseban proces (worker) periodično (npr. na svakih 30 minuta) proverava prognozu za najviše tačke staza koje imaju bar jednog pratioca.
- **REQ-46** Ako se za naredna 24 sata najavi nevreme (npr. grmljavina, vetar iznad zadatog praga ili obilne padavine), svi korisnici koji prate tu stazu dobijaju upozorenje u realnom vremenu (WebSocket) sa nazivom staze i vrstom najavljenog nevremena.
- **REQ-47** Pragovi nevremena (npr. vetar iznad 60 km/h) zadaju se u konfiguraciji i isti su za sve staze.
- **REQ-48** Upozorenje se čuva i u bazi i prikazuje u listi obaveštenja, kako bi ga pratilac koji u tom trenutku nije prijavljen video pri sledećem ulasku.
- **REQ-49** Ako API nije dostupan, provera preskače taj ciklus.
- **REQ-50** Za istu stazu i isti događaj upozorenje se šalje samo jednom (ključ sa TTL-om u Redis-u).
- **REQ-51** Provera nevremena koristi isti keš i isti circuit breaker kao i prikaz prognoze. (Ovaj odeljak se boduje u okviru stavki o kešu i procesima.)

### Upravljanje komentarima

Korisnik, bilo da je autor ili planinar, može da ostavi komentar na stazu. Komentari se ostavljaju u
sledećem formatu:

- Naslov
- Tekst
- Slika sa staze (opciono)

Kada korisnik ostavi komentar na neku stazu, autoru te staze stiže imejl koji ga obaveštava ko je
ostavio komentar, na koju stazu, kao i tekst samog komentara.

- **REQ-52** Korisnik (autor ili planinar) može da ostavi komentar na stazu u formatu: naslov, tekst, slika sa staze (opciono).
- **REQ-53** Kada korisnik ostavi komentar, autoru te staze stiže imejl sa informacijom ko je ostavio komentar, na koju stazu, i tekstom komentara.

### Pregled profila autora

Drugi korisnici mogu da pristupe stranici na kojoj se prikazuju informacije o autoru staze. Na toj
stranici treba prikazati osnovne podatke o autoru, datum kada se pridružio platformi, ukupan broj
njegovih staza, prosečnu ocenu, najviši vrh koji je osvojio (najveća nadmorska visina među stazama
koje je zabeležio u dnevniku) i listu svih staza koje je objavio.

- **REQ-54** Drugi korisnici mogu da pristupe stranici profila autora staze koja prikazuje: osnovne podatke o autoru, datum pridruživanja platformi, ukupan broj njegovih staza, prosečnu ocenu, najviši osvojeni vrh (najveća nadmorska visina među stazama koje je zabeležio u dnevniku) i listu svih staza koje je objavio.

### Generisanje izveštaja

Administrator ima uvid u ukupan broj korisnika (autora i planinara) i ukupan broj staza na platformi i
može da generiše izveštaj u PDF formatu koji sadrži:

- top pet autora na platformi na osnovu prosečne ocene
- najposećeniji planinski masiv (masiv sa najviše zabeleženih prelazaka)
- ukupan broj zabeleženih prelazaka

- **REQ-55** Administrator ima uvid u ukupan broj korisnika (autora i planinara) i ukupan broj staza na platformi.
- **REQ-56** Administrator može da generiše izveštaj u PDF formatu koji sadrži: top pet autora na osnovu prosečne ocene; najposećeniji planinski masiv (masiv sa najviše zabeleženih prelazaka); ukupan broj zabeleženih prelazaka.

### Upotreba Redis-a

Pored praćenja neuspešnih prijava, Redis se koristi za:

- keširanje liste najpopularnijih staza (npr. po oceni ili broju omiljenih)
- keširanje top liste autora
- keširanje vremenske prognoze, čuvanje stanja circuit breaker-a i sprečavanje duplih upozorenja o nevremenu
- invalidaciju keša pri promeni podataka (nova ocena, nova staza, brisanje)

Obavezno definisati TTL i strategiju invalidacije keša. Keš prognoze se ne invalidira ručno, već ističe
po TTL-u (izuzetak je izmena koordinata vrha staze).

- **REQ-57** Redis kešira listu najpopularnijih staza (npr. po oceni ili broju omiljenih).
- **REQ-58** Redis kešira top listu autora.
- **REQ-59** Redis se koristi za keširanje vremenske prognoze, čuvanje stanja circuit breaker-a i sprečavanje duplih upozorenja o nevremenu (videti REQ-38, REQ-39, REQ-43, REQ-50).
- **REQ-60** Keš se invalidira pri promeni podataka (nova ocena, nova staza, brisanje).
- **REQ-61** Obavezno definisati TTL i strategiju invalidacije keša.
- **REQ-62** Keš prognoze se ne invalidira ručno, već ističe po TTL-u; izuzetak je izmena koordinata vrha staze.

### Upotreba procesa

U okviru projekta neophodno je na smislenim mestima upotrebiti zasebne procese (multiprocessing
ili worker), npr.:

- generisanje PDF izveštaja
- slanje imejl obaveštenja, tako da ne blokira HTTP zahtev
- periodična provera prognoze i slanje upozorenja o nevremenu pratiocima staza

- **REQ-63** Na smislenim mestima upotrebiti zasebne procese (multiprocessing ili worker), npr.: generisanje PDF izveštaja; slanje imejl obaveštenja tako da ne blokira HTTP zahtev; periodična provera prognoze i slanje upozorenja o nevremenu pratiocima staza.

---

## Deployment (opciono)

Aplikaciju je moguće javno pustiti u rad koristeći besplatne servise. Predlog:

| Komponenta | Besplatna opcija |
|---|---|
| Client | Vercel, Netlify ili Cloudflare Pages |
| Engine (Flask + WebSocket) | Render (free web service) |
| Baza | Neon ili Supabase (PostgreSQL) |
| Redis | Upstash ili Redis Cloud (free tier) |
| Imejl | Brevo, Mailtrap ili Gmail SMTP sa app password-om |
| Slike | Cloudinary (free tier) |
| Vremenska prognoza | Open-Meteo (bez API ključa) ili OpenWeatherMap (free tier) |

- Besplatni servisi na Render-u obično nemaju trajni disk, pa slike ne treba čuvati lokalno, već na Cloudinary-ju ili u bazi.
- Besplatni backend zna da „zaspi“ posle perioda neaktivnosti, pa prvi zahtev traje duže.
- Konfiguraciju (ključevi, URL-ovi, JWT secret) držati u environment promenljivama, ne u kodu.
- Podesiti CORS tako da dozvoljava samo URL klijenta.
- Za WebSocket u produkciji koristiti odgovarajući server (npr. gunicorn sa eventlet/gevent workerom).
- Uslovi besplatnih planova se menjaju, pa pre izbora proverite aktuelna ograničenja.

- **REQ-64** `[opciono]` Aplikaciju je moguće javno pustiti u rad koristeći besplatne servise (predlog u tabeli iznad).
- **REQ-65** `[opciono]` Ako se aplikacija pušta na servis bez trajnog diska (npr. Render), slike ne čuvati lokalno, već na Cloudinary-ju ili u bazi.
- **REQ-66** `[opciono]` Konfiguraciju (ključevi, URL-ovi, JWT secret) držati u environment promenljivama, ne u kodu. *(podela rada ovo ipak traži: Č4, „tajne samo u env promenljivim“)*
- **REQ-67** `[opciono]` Podesiti CORS tako da dozvoljava samo URL klijenta. *(podela rada ovo ipak traži: Č4, „CORS“ u radu na više računara)*
- **REQ-68** `[opciono]` Za WebSocket u produkciji koristiti odgovarajući server (npr. gunicorn sa eventlet/gevent workerom).

---

## Napomene

- Neophodno je imati validaciju kako na klijentskoj strani, tako i na strani servera.
- Lozinke se moraju čuvati hešovane, nikako u čitljivom formatu.
- Koristiti relacionu (SQL) bazu podataka, npr. PostgreSQL ili MySQL (nikako ne koristiti SQLite).
- Istražiti načine organizacije projekta kako u React/Angular, tako i u Flask-u (struktura foldera).
- Ukoliko se odlučite za React, koristiti Vite.js alat.
- Koristiti ORM za komunikaciju sa bazom podataka (npr. SQLAlchemy).
- Koristiti virtuelno okruženje (venv, pipenv...).
- Na odbranu projekta doći sa pripremljenim podacima za testiranje.

- **REQ-69** Validacija je neophodna i na klijentskoj i na serverskoj strani.
- **REQ-70** Lozinke se moraju čuvati hešovane, nikako u čitljivom formatu.
- **REQ-71** Koristiti relacionu (SQL) bazu, npr. PostgreSQL ili MySQL; nikako ne koristiti SQLite.
- **REQ-72** Projekat organizovati smisleno i u React/Angular i u Flask delu (struktura foldera).
- **REQ-73** Ukoliko se koristi React, koristiti Vite.js alat.
- **REQ-74** Za komunikaciju sa bazom koristiti ORM (npr. SQLAlchemy).
- **REQ-75** Koristiti virtuelno okruženje (venv, pipenv...).
- **REQ-76** Na odbranu projekta doći sa pripremljenim podacima za testiranje.

---

## Način ocenjivanja

| Stavka | Poeni |
|---|---|
| Aplikacija je funkcionalna i postoji Flask aplikacija + baza podataka | 51 |
| Zaseban UI projekat (React, Angular...) koji komunicira sa Engine-om | 10 |
| Implementacija keš baze podataka | 14 |
| Korišćenje procesa prilikom implementacije | 5 |
| Dokerizacija aplikacije (moraju sve komponente) | 10 |
| Pokretanje na više računara | 5 |
| Prisustvo na vežbama | do 5 |

**BROJ OSVOJENIH POENA SE MNOŽI SA 0.9**

- **REQ-77** Zaseban UI projekat (React, Angular...) koji komunicira sa Engine-om.
- **REQ-78** Dokerizacija aplikacije: sve komponente moraju biti dokerizovane.
- **REQ-79** Aplikacija mora moći da se pokrene na više računara.

---

## Indeks zahteva

| Odeljak | REQ |
|---|---|
| Arhitektura i komponente | REQ-01 – REQ-07 |
| Autentifikacija | REQ-08 – REQ-11 |
| Upravljanje korisnicima | REQ-12 – REQ-21 |
| Upravljanje planinarskim stazama | REQ-22 – REQ-27 |
| Dnevnik prelazaka | REQ-28 – REQ-31 |
| Omiljene staze i praćenje | REQ-32 – REQ-34 |
| Uslovi na vrhu, keš, circuit breaker | REQ-35 – REQ-44 |
| Upozorenje o nevremenu | REQ-45 – REQ-51 |
| Upravljanje komentarima | REQ-52 – REQ-53 |
| Pregled profila autora | REQ-54 |
| Generisanje izveštaja | REQ-55 – REQ-56 |
| Upotreba Redis-a | REQ-57 – REQ-62 |
| Upotreba procesa | REQ-63 |
| Deployment (ceo odeljak opciono) | REQ-64 – REQ-68 |
| Napomene | REQ-69 – REQ-76 |
| Način ocenjivanja | REQ-77 – REQ-79 |
