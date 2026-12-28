import json

from sqlalchemy import func, select

from app.db import SessionLocal
from app.main import create_job
from app.models import IngestedRecord, IngestionError
from app.pipeline import EventSink, Pipeline
from app.sources.demo import DemoSource


class FailingSink:
    def __init__(self):
        self.calls = 0

    def publish(self, payload):
        self.calls += 1
        raise RuntimeError("broker down")


def run(source_name="demo", limit=60, sink=None, factory=None):
    sink = sink or EventSink()
    with SessionLocal() as db:
        job = create_job(db, source_name, limit, "test")
    p = Pipeline(SessionLocal, sink, source_factory=factory or (lambda n: DemoSource(seconds=0.3)))
    return p.run(job.id), sink


def test_demo_pipeline_counts(db_reset):
    job, sink = run(limit=60)
    assert job.status == "completed"
    assert job.discovered == 60
    # i=24 i i=49 imaju "mirror" duplikat; i=23 je neispravan sadrzaj, i=49 (i njegov mirror) vraca 404
    assert job.duplicates == 1
    assert job.failed == 3
    assert job.ingested == 60 - 1 - 3
    events = sink.publisher.sent
    assert len(events) == job.ingested
    payload = events[0]["payload"]
    assert events[0]["routing_key"] == "track.ingested"
    assert payload["file_path"].startswith("demo/") and payload["checksum"] and payload["license"]
    with SessionLocal() as db:
        stages = {e.stage for e in db.scalars(select(IngestionError))}
        assert {"download", "validate"} <= stages


def test_incomplete_metadata_normalized(db_reset):
    job, sink = run(limit=60)
    by_id = {e["payload"]["source_id"]: e["payload"] for e in sink.publisher.sent}
    assert by_id["demo-7"]["genre"] is None and by_id["demo-7"]["album"] is None
    assert by_id["demo-11"]["title"].startswith("Bez naslova")


def test_rerun_is_repeatable(db_reset):
    first, _ = run(limit=30)
    second, sink = run(limit=30)
    assert second.ingested == 0
    assert second.already_present == first.ingested + first.duplicates
    # neuspeli zapis (i=23) se ponovo pokusava
    assert second.failed == 1
    assert sink.publisher.sent == []


def test_failed_records_give_up_after_max_attempts(db_reset):
    for _ in range(3):
        run(limit=25)
    job, _ = run(limit=25)
    assert job.skipped == 1 and job.failed == 0


def test_publish_failure_then_republish(db_reset):
    failing = FailingSink()
    job, _ = run(limit=5, sink=failing)
    assert job.ingested == 0 and job.failed == 5
    with SessionLocal() as db:
        stored = db.scalar(select(func.count(IngestedRecord.id)).where(IngestedRecord.status == "stored"))
        assert stored == 5
    job2, sink = run(limit=5)
    assert job2.ingested == 5 and len(sink.publisher.sent) == 5
    assert json.loads(json.dumps(sink.publisher.sent[0]["payload"]))["source"] == "demo"


def test_checksum_duplicate_detected(db_reset):
    class SameAudio(DemoSource):
        def fetch_audio(self, record):
            return super().fetch_audio(type(record)(source_id="demo-1", genre="Pop"))

        def _meta(self, i):
            rec = super()._meta(i)
            rec.duration = None  # bez trajanja -> racuna se iz fajla
            return rec

    job, _ = run(limit=3, factory=lambda n: SameAudio(seconds=0.3))
    assert job.ingested == 1 and job.duplicates == 2


def test_missing_license_is_skipped(db_reset):
    class NoLicense(DemoSource):
        def _meta(self, i):
            rec = super()._meta(i)
            rec.license = None
            return rec

    job, _ = run(limit=3, factory=lambda n: NoLicense(seconds=0.3))
    assert job.skipped == 3 and job.ingested == 0


def test_unexpected_source_error_is_logged(db_reset):
    class Broken(DemoSource):
        def fetch_audio(self, record):
            raise ValueError("boom")

    job, _ = run(limit=2, factory=lambda n: Broken(seconds=0.3))
    assert job.failed == 2 and job.status == "completed"


def test_unavailable_source_fails_job(db_reset):
    class Unavailable(DemoSource):
        def available(self):
            return False, "nema ključa"

    job, _ = run(limit=2, factory=lambda n: Unavailable())
    assert job.status == "failed" and "nema ključa" in job.message
