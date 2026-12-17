# FINComposer

Platforma za pretrazivanje, strimovanje i preporuku muzike (mikroservisna arhitektura).

Repozitorijum je u izradi. Struktura:

* `shared/` - zajednicka Python biblioteka za sve servise (JWT, RabbitMQ dogadjaji, baza)
* `services/` - mikroservisi (FastAPI)
* `frontend/` - React aplikacija
* `infra/` - inicijalizacija infrastrukture
## Servisi

### playlist-service (`services/playlist`)
Licne plejliste korisnika: pravljenje, izmena, brisanje, dodavanje i uklanjanje zapisa, promena redosleda i pustanje.

* privatnu plejlistu vidi i menja samo vlasnik (ili administrator); javnu mogu da vide svi prijavljeni korisnici
* dodavanje nepostojeceg zapisa vraca 404, a ponovno dodavanje istog zapisa 409 (bez duplikata)
* novi redosled mora da sadrzi tacno iste zapise kao plejlista, inace 422
* pustanje prazne plejliste vraca praznu listu i poruku "Plejlista je prazna"; nedostupni zapisi se preskacu

### history-service (`services/history`)
Belezi dogadjaje slusanja i salje ih servisu za preporuke preko RabbitMQ-a.

* `started` - zapoceta reprodukcija (ne racuna se kao slusanje)
* `skipped` - korisnik je presao na drugi zapis pre kraja
* `completed` - racuna se kao slusanje ako je odslusano bar 80% trajanja ili bar 240 s
* ako RabbitMQ nije dostupan, dogadjaji ostaju u bazi (outbox) i salju se kasnije