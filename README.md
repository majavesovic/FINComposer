# FINComposer

Platforma za pretrazivanje, strimovanje i preporuku muzike (mikroservisna arhitektura).

Repozitorijum je u izradi. Struktura:

* `shared/` - zajednicka Python biblioteka za sve servise (JWT, RabbitMQ dogadjaji, baza)
* `services/` - mikroservisi (FastAPI)
* `frontend/` - React aplikacija
* `infra/` - inicijalizacija infrastrukture
