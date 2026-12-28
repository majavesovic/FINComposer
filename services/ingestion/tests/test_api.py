from app.cli import main as cli_main
from app.db import SessionLocal
from app.main import create_job
from app.models import IngestionJob

from .conftest import auth


def test_health(client):
    assert client.get("/health").json()["service"] == "ingestion"


def test_admin_only(client):
    assert client.post("/ingestion/jobs", json={"source": "demo", "limit": 5}).status_code == 401
    assert client.post("/ingestion/jobs", json={"source": "demo", "limit": 5},
                       headers=auth("user")).status_code == 403
    assert client.get("/ingestion/jobs", headers=auth("user")).status_code == 403


def test_start_job_and_inspect(client):
    r = client.post("/ingestion/jobs", json={"source": "demo", "limit": 30}, headers=auth())
    assert r.status_code == 202, r.text
    job = r.json()
    assert job["status"] == "completed" and job["ingested"] > 0
    assert client.get(f"/ingestion/jobs/{job['id']}", headers=auth()).json()["id"] == job["id"]
    assert client.get("/ingestion/jobs/999", headers=auth()).status_code == 404
    assert len(client.get("/ingestion/jobs", headers=auth()).json()) == 1
    errors = client.get(f"/ingestion/jobs/{job['id']}/errors", headers=auth()).json()
    assert errors and errors[0]["stage"] in {"download", "validate"}
    stats = client.get("/ingestion/stats", headers=auth("user")).json()
    assert stats["published_total"] == job["ingested"] and stats["published_by_source"] == {"demo": job["ingested"]}
    assert stats["last_job"]["id"] == job["id"]
    assert len(client.sink.publisher.sent) == job["ingested"]


def test_invalid_source(client):
    assert client.post("/ingestion/jobs", json={"source": "spotify"}, headers=auth()).status_code == 400
    r = client.post("/ingestion/jobs", json={"source": "jamendo"}, headers=auth())
    assert r.status_code == 400 and "JAMENDO_CLIENT_ID" in r.json()["detail"]
    assert client.post("/ingestion/jobs", json={"source": "demo", "limit": 0}, headers=auth()).status_code == 422


def test_conflict_when_job_active(client):
    with SessionLocal() as db:
        job = create_job(db, "demo", 5, "x")
        job.status = "running"
        db.commit()
    assert client.post("/ingestion/jobs", json={"source": "demo"}, headers=auth()).status_code == 409
    r = client.post(f"/ingestion/jobs/{job.id}/cancel", headers=auth())
    assert r.status_code == 200 and r.json()["status"] == "cancelling"
    assert client.post(f"/ingestion/jobs/{job.id}/cancel", headers=auth()).status_code == 409
    assert client.post("/ingestion/jobs/999/cancel", headers=auth()).status_code == 404


def test_cancelled_job_stops(client):
    """Korisnik otkaze posao dok je u toku - obrada se zaustavlja posle tekuceg zapisa."""
    from app.main import pipeline
    from app.pipeline import Pipeline
    from app.sources.demo import DemoSource

    with SessionLocal() as db:
        job = create_job(db, "demo", 50, "x")

    class CancelAfterTwo(DemoSource):
        def iter_records(self, limit):
            for i, rec in enumerate(super().iter_records(limit)):
                if i == 2:
                    with SessionLocal() as db2:
                        db2.get(IngestionJob, job.id).status = "cancelling"
                        db2.commit()
                yield rec

    done = Pipeline(SessionLocal, pipeline().sink, source_factory=lambda n: CancelAfterTwo(seconds=0.2)).run(job.id)
    assert done.status == "cancelled" and done.discovered == 2


def test_sources_listing(client):
    names = {s["name"]: s for s in client.get("/ingestion/sources", headers=auth()).json()}
    assert names["demo"]["available"] is True
    assert names["jamendo"]["available"] is False
    assert set(names) == {"demo", "internet_archive", "internet_archive_srb", "jamendo", "fma", "local"}


def test_cli(db_reset, capsys):
    assert cli_main(["--source", "demo", "--limit", "3"]) == 0
    assert "completed" in capsys.readouterr().out
