"""Ponovljiv ingestion tok: otkrivanje -> normalizacija -> deduplikacija -> preuzimanje ->
provera integriteta -> upis u skladiste -> događaj track.ingested (katalog indeksira asinhrono)."""
from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timezone
from typing import Callable

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from fincommon.events import EventPublisher
from fincommon.security import internal_headers

from .models import IngestedRecord, IngestionError, IngestionJob
from .normalize import canonical_genre, clean_text, dedup_key, split_artists
from .sources.base import FetchError, RawRecord, Source
from .sources.registry import get_source
from .storage import InvalidAudio, audio_duration, checksum, save_audio, validate_audio

log = logging.getLogger("ingestion.pipeline")
MAX_ATTEMPTS = int(os.getenv("INGEST_MAX_ATTEMPTS", "3"))
CATALOG_QUEUE = {"catalog.track-ingested": ["track.ingested"]}
run_lock = threading.Lock()


class EventSink:
    """Objavljuje track.ingested na RabbitMQ (ili cuva u memoriji kad broker nije podesen)."""

    def __init__(self, publisher: EventPublisher | None = None):
        self.publisher = publisher or EventPublisher(declare=CATALOG_QUEUE)

    def publish(self, payload: dict) -> None:
        self.publisher.publish("track.ingested", payload)


class HttpSink:  # pragma: no cover - rezervni put bez brokera
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")

    def publish(self, payload: dict) -> None:
        r = httpx.post(f"{self.base_url}/catalog/internal/index", json=payload, headers=internal_headers(),
                       timeout=10)
        r.raise_for_status()


def make_sink():
    publisher = EventPublisher(declare=CATALOG_QUEUE)
    if not publisher.enabled and os.getenv("INGEST_DIRECT_INDEX") == "1":  # pragma: no cover
        return HttpSink(os.getenv("CATALOG_SERVICE_URL", "http://catalog-service:8000"))
    return EventSink(publisher)


class Pipeline:
    def __init__(self, session_factory: Callable[[], Session], sink, source_factory=get_source):
        self.session_factory = session_factory
        self.sink = sink
        self.source_factory = source_factory

    # ---------------- pomocne ----------------
    def _error(self, db: Session, job: IngestionJob, source_id: str | None, stage: str, message: str):
        log.warning("[job %s] %s %s: %s", job.id, stage, source_id, message)
        db.add(IngestionError(job_id=job.id, source_id=source_id, stage=stage, message=message[:2000]))

    def _record(self, db: Session, job: IngestionJob, source: str, raw: RawRecord) -> IngestedRecord:
        rec = db.scalar(select(IngestedRecord).where(IngestedRecord.source == source,
                                                     IngestedRecord.source_id == raw.source_id))
        if rec is None:
            rec = IngestedRecord(source=source, source_id=raw.source_id, status="new", attempts=0)
            db.add(rec)
        rec.job_id = job.id
        return rec

    def _publish(self, db: Session, job: IngestionJob, rec: IngestedRecord, size: int = 0) -> bool:
        try:
            self.sink.publish(json.loads(rec.payload))
        except Exception as exc:
            rec.error = f"Objava događaja nije uspela: {exc}"
            self._error(db, job, rec.source_id, "publish", rec.error)
            job.failed += 1
            return False
        rec.status = "published"
        rec.error = None
        job.ingested += 1
        job.bytes_downloaded += size
        return True

    def _fail(self, db, job, rec, stage, message):
        rec.status = "failed"
        rec.error = message
        job.failed += 1
        self._error(db, job, rec.source_id, stage, message)

    def _is_duplicate_key(self, db: Session, key: str, source_id: str) -> bool:
        return db.scalar(select(IngestedRecord.id).where(
            IngestedRecord.dedup_key == key, IngestedRecord.status.in_(["published", "stored"]),
            IngestedRecord.source_id != source_id).limit(1)) is not None

    # ---------------- obrada jednog zapisa ----------------
    def process(self, db: Session, job: IngestionJob, source: Source, raw: RawRecord) -> str:
        job.discovered += 1
        existing = db.scalar(select(IngestedRecord).where(IngestedRecord.source == source.name,
                                                          IngestedRecord.source_id == raw.source_id))
        if existing and existing.status in ("published", "duplicate", "skipped"):
            job.already_present += 1
            return "already_present"
        if existing and existing.status == "failed" and existing.attempts >= MAX_ATTEMPTS:
            job.skipped += 1
            return "gave_up"
        rec = self._record(db, job, source.name, raw)
        if rec.status == "stored" and rec.payload:  # fajl je već sačuvan, samo ponovi objavu
            return "published" if self._publish(db, job, rec) else "failed"
        rec.attempts += 1

        title = clean_text(raw.title) or f"Bez naslova ({raw.source_id[-40:]})"
        artists = split_artists(raw.artists) or ["Nepoznat izvođač"]
        genre = canonical_genre(raw.genre)
        rec.title, rec.artist = title, artists[0]
        if not clean_text(raw.license):
            rec.status = "skipped"
            rec.error = "Licenca nije poznata - zapis se ne preuzima"
            job.skipped += 1
            self._error(db, job, raw.source_id, "metadata", rec.error)
            return "skipped"
        if raw.duration:
            key = dedup_key(title, artists[0], raw.duration)
            rec.dedup_key = key
            if self._is_duplicate_key(db, key, raw.source_id):
                rec.status = "duplicate"
                job.duplicates += 1
                return "duplicate"
        try:
            data = source.fetch_audio(raw)
        except FetchError as exc:
            self._fail(db, job, rec, "download", str(exc))
            return "failed"
        except Exception as exc:  # neocekivana greška izvora ne sme da prekine ceo posao
            self._fail(db, job, rec, "download", f"{type(exc).__name__}: {exc}")
            return "failed"
        try:
            ext = validate_audio(data)
        except InvalidAudio as exc:
            self._fail(db, job, rec, "validate", str(exc))
            return "failed"
        digest = checksum(data)
        rec.checksum = digest
        if db.scalar(select(IngestedRecord.id).where(IngestedRecord.checksum == digest,
                                                     IngestedRecord.status.in_(["published", "stored"]),
                                                     IngestedRecord.id != (rec.id or -1)).limit(1)):
            rec.status = "duplicate"
            job.duplicates += 1
            return "duplicate"
        duration = raw.duration or audio_duration(data, ext)
        if not raw.duration:
            key = dedup_key(title, artists[0], duration)
            rec.dedup_key = key
            if duration and self._is_duplicate_key(db, key, raw.source_id):
                rec.status = "duplicate"
                job.duplicates += 1
                return "duplicate"
        rel = save_audio(source.name, data, ext, digest)
        rec.file_path = rel
        rec.payload = json.dumps({
            "source": source.name, "source_id": raw.source_id, "title": title, "artists": artists,
            "album": clean_text(raw.album), "genre": genre, "duration": duration, "year": raw.year,
            "source_url": raw.source_url, "license": clean_text(raw.license), "file_path": rel,
            "file_size": len(data), "checksum": digest,
        })
        rec.status = "stored"
        db.flush()
        return "published" if self._publish(db, job, rec, len(data)) else "failed"

    # ---------------- ceo posao ----------------
    def run(self, job_id: int) -> IngestionJob:
        with run_lock, self.session_factory() as db:
            job = db.get(IngestionJob, job_id)
            job.status = "running"
            job.started_at = datetime.now(timezone.utc)
            db.commit()
            try:
                source = self.source_factory(job.source)
                ok, msg = source.available()
                if not ok:
                    raise RuntimeError(msg)
                for raw in source.iter_records(job.requested_limit):
                    db.refresh(job, ["status"])
                    if job.status == "cancelling":
                        job.status = "cancelled"
                        break
                    try:
                        self.process(db, job, source, raw)
                    except Exception as exc:  # pragma: no cover - zastita od neocekivanih grešaka
                        db.rollback()
                        job = db.get(IngestionJob, job_id)
                        job.failed += 1
                        self._error(db, job, raw.source_id, "process", f"{type(exc).__name__}: {exc}")
                    db.commit()
                if job.status == "running":
                    job.status = "completed"
                job.message = (f"Novih: {job.ingested}, već postoji: {job.already_present}, duplikata: "
                               f"{job.duplicates}, preskočeno: {job.skipped}, grešaka: {job.failed}")
            except Exception as exc:
                db.rollback()
                job = db.get(IngestionJob, job_id)
                job.status = "failed"
                job.message = f"{type(exc).__name__}: {exc}"
                self._error(db, job, None, "discover", job.message)
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(job)
            log.info("[job %s] %s - %s", job.id, job.status, job.message)
            return job
