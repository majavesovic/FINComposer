"""ingestion-service: scraper-i, ponovljivo prikupljanje audio arhive i objava track.ingested događaja."""
import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from fincommon.db import wait_for_db
from fincommon.security import CurrentUser, get_current_user, require_admin

from .db import Base, SessionLocal, engine, get_db
from .models import IngestedRecord, IngestionError, IngestionJob
from .pipeline import Pipeline, make_sink, run_lock
from .sources.registry import SOURCES, get_source

log = logging.getLogger("ingestion-service")
logging.basicConfig(level=logging.INFO)
state: dict = {}


class JobIn(BaseModel):
    source: str = "demo"
    limit: int = Field(default=100, ge=1, le=20000)


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    source: str
    requested_limit: int
    status: str
    discovered: int
    ingested: int
    already_present: int
    duplicates: int
    skipped: int
    failed: int
    bytes_downloaded: int
    message: Optional[str]
    created_by: Optional[str]
    created_at: datetime
    started_at: Optional[datetime]
    finished_at: Optional[datetime]


def pipeline() -> Pipeline:
    if "pipeline" not in state:
        state["pipeline"] = Pipeline(SessionLocal, make_sink())
    return state["pipeline"]


def launch(job_id: int) -> None:
    if os.getenv("INGEST_SYNC") == "1":
        pipeline().run(job_id)
    else:  # pragma: no cover - pozadinska nit
        threading.Thread(target=pipeline().run, args=(job_id,), daemon=True, name=f"job-{job_id}").start()


def create_job(db: Session, source: str, limit: int, user: Optional[str]) -> IngestionJob:
    job = IngestionJob(source=source, requested_limit=limit, status="queued", created_by=user)
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def auto_seed() -> None:  # pragma: no cover - pokrece se pri startu kontejnera
    n = int(os.getenv("AUTO_SEED_DEMO", "0"))
    if n <= 0:
        return
    time.sleep(float(os.getenv("AUTO_SEED_DELAY", "5")))
    with SessionLocal() as db:
        if db.scalar(select(func.count(IngestedRecord.id)).where(IngestedRecord.status == "published")):
            return
        job = create_job(db, "demo", n, "auto-seed")
    log.info("Automatsko punjenje demo podacima: %s zapisa (job %s)", n, job.id)
    pipeline().run(job.id)


@asynccontextmanager
async def lifespan(app: FastAPI):
    wait_for_db(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:  # poslovi prekinuti restartom
        db.execute(update(IngestionJob).where(IngestionJob.status.in_(["running", "queued", "cancelling"]))
                   .values(status="failed", message="Prekinuto restartom servisa"))
        db.commit()
    if os.getenv("AUTO_SEED_DEMO"):  # pragma: no cover
        threading.Thread(target=auto_seed, daemon=True).start()
    yield


app = FastAPI(title="FINComposer ingestion-service", version="1.0.0", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "service": "ingestion"}


@app.get("/ingestion/sources")
def sources(admin: CurrentUser = Depends(require_admin)):
    out = []
    for name, cls in SOURCES.items():
        ok, msg = cls().available()
        out.append({"name": name, "description": cls.description, "available": ok, "message": msg})
    return out


@app.post("/ingestion/jobs", response_model=JobOut, status_code=202)
def start_job(data: JobIn, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    if data.source not in SOURCES:
        raise HTTPException(400, f"Nepoznat izvor '{data.source}'. Dostupni: {', '.join(SOURCES)}")
    ok, msg = get_source(data.source).available()
    if not ok:
        raise HTTPException(400, f"Izvor nije dostupan: {msg}")
    running = db.scalar(select(IngestionJob).where(IngestionJob.status.in_(["queued", "running"])))
    if running or run_lock.locked():
        raise HTTPException(409, "Već postoji aktivan ingestion posao")
    job = create_job(db, data.source, data.limit, admin.username)
    launch(job.id)
    db.refresh(job)
    return job


@app.get("/ingestion/jobs", response_model=list[JobOut])
def list_jobs(admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    return list(db.scalars(select(IngestionJob).order_by(IngestionJob.id.desc()).limit(50)))


@app.get("/ingestion/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: int, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    job = db.get(IngestionJob, job_id)
    if not job:
        raise HTTPException(404, "Posao ne postoji")
    return job


@app.get("/ingestion/jobs/{job_id}/errors")
def job_errors(job_id: int, limit: int = 100, admin: CurrentUser = Depends(require_admin),
               db: Session = Depends(get_db)):
    rows = db.scalars(select(IngestionError).where(IngestionError.job_id == job_id)
                      .order_by(IngestionError.id).limit(min(limit, 1000)))
    return [{"source_id": e.source_id, "stage": e.stage, "message": e.message, "created_at": e.created_at}
            for e in rows]


@app.post("/ingestion/jobs/{job_id}/cancel", response_model=JobOut)
def cancel_job(job_id: int, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    job = db.get(IngestionJob, job_id)
    if not job:
        raise HTTPException(404, "Posao ne postoji")
    if job.status not in ("queued", "running"):
        raise HTTPException(409, "Posao nije aktivan")
    job.status = "cancelling"
    db.commit()
    return job


@app.get("/ingestion/stats")
def stats(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    by_status = {s: c for s, c in db.execute(select(IngestedRecord.status, func.count(IngestedRecord.id))
                                             .group_by(IngestedRecord.status))}
    by_source = {s: c for s, c in db.execute(
        select(IngestedRecord.source, func.count(IngestedRecord.id))
        .where(IngestedRecord.status == "published").group_by(IngestedRecord.source))}
    last = db.scalar(select(IngestionJob).order_by(IngestionJob.id.desc()).limit(1))
    return {"records_by_status": by_status, "published_by_source": by_source,
            "published_total": by_status.get("published", 0),
            "errors_total": db.scalar(select(func.count(IngestionError.id))) or 0,
            "last_job": JobOut.model_validate(last).model_dump() if last else None}
