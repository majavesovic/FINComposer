"""history-service: belezi događaje slušanja i objavljuje ih asinhrono (RabbitMQ, outbox obrazac).

Razlikovanje događaja:
* started   - zapocela reprodukcija (ne smatra se slusanjem);
* skipped   - korisnik je presao na drugi zapis pre kraja;
* completed - plejer je stigao do kraja; racuna se kao STVARNO SLUŠANJE samo ako je
  odslušano >= 80% trajanja ili >= 240 s (counts_as_listen=True).
"""
import logging
import math
import os
import threading
import time
import uuid
from contextlib import asynccontextmanager
from typing import Literal, Optional

from fastapi import Depends, FastAPI, Query
from pydantic import BaseModel, Field
from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from fincommon.clients import CatalogClient, ServiceUnavailable
from fincommon.db import wait_for_db
from fincommon.events import EventPublisher, make_event
from fincommon.security import CurrentUser, get_current_user

from .db import Base, SessionLocal, engine, get_db
from .models import ListeningEvent

log = logging.getLogger("history-service")
logging.basicConfig(level=logging.INFO)
QUEUES = {"recommendation.listening": ["listening.*"]}
FULL_LISTEN_RATIO = 0.8
FULL_LISTEN_SECONDS = 240
state: dict = {}


def get_publisher() -> EventPublisher:
    if "publisher" not in state:
        state["publisher"] = EventPublisher(declare=QUEUES)
    return state["publisher"]


def get_catalog() -> CatalogClient:
    return CatalogClient()


def is_full_listen(event_type: str, position: float, duration: Optional[float]) -> bool:
    if event_type != "completed":
        return False
    if duration and duration > 0:
        return position >= min(duration * FULL_LISTEN_RATIO, FULL_LISTEN_SECONDS)
    return position >= 30


def event_payload(ev: ListeningEvent) -> dict:
    return {"user_id": ev.user_id, "track_id": ev.track_id, "event_type": ev.event_type,
            "play_id": ev.play_id, "position_sec": ev.position_sec, "duration_sec": ev.duration_sec,
            "counts_as_listen": ev.counts_as_listen}


def publish(ev: ListeningEvent, publisher: EventPublisher) -> bool:
    try:
        event = make_event(f"listening.{ev.event_type}", event_payload(ev))
        event["event_id"] = ev.event_id
        publisher.publish(f"listening.{ev.event_type}", event["payload"], event=event)
        ev.published = True
        return True
    except Exception as exc:
        log.warning("Događaj %s ostaje u outbox-u: %s", ev.event_id, exc)
        return False


def flush_outbox(db: Session, publisher: EventPublisher, batch: int = 200) -> int:
    sent = 0
    for ev in db.scalars(select(ListeningEvent).where(ListeningEvent.published.is_(False))
                         .order_by(ListeningEvent.id).limit(batch)):
        if not publish(ev, publisher):
            break
        sent += 1
    db.commit()
    return sent


def outbox_loop(stop: threading.Event) -> None:  # pragma: no cover - pozadinska nit
    while not stop.wait(float(os.getenv("OUTBOX_INTERVAL", "10"))):
        try:
            with SessionLocal() as db:
                flush_outbox(db, get_publisher())
        except Exception:
            log.exception("Outbox greška")


@asynccontextmanager
async def lifespan(app: FastAPI):
    wait_for_db(engine)
    Base.metadata.create_all(engine)
    stop = threading.Event()
    if get_publisher().enabled:  # pragma: no cover
        threading.Thread(target=outbox_loop, args=(stop,), daemon=True).start()
    yield
    stop.set()


app = FastAPI(title="FINComposer history-service", version="1.0.0", lifespan=lifespan)


class EventIn(BaseModel):
    track_id: int = Field(gt=0)
    event_type: Literal["started", "completed", "skipped"]
    play_id: Optional[str] = Field(default=None, max_length=64)
    position_sec: float = Field(default=0, ge=0)
    duration_sec: Optional[float] = Field(default=None, ge=0)


@app.get("/health")
def health():
    return {"status": "ok", "service": "history"}


@app.post("/history/events", status_code=202)
def record_event(data: EventIn, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db),
                 publisher: EventPublisher = Depends(get_publisher)):
    ev = ListeningEvent(event_id=uuid.uuid4().hex, user_id=user.id, track_id=data.track_id,
                        event_type=data.event_type, play_id=data.play_id, position_sec=data.position_sec,
                        duration_sec=data.duration_sec,
                        counts_as_listen=is_full_listen(data.event_type, data.position_sec, data.duration_sec))
    db.add(ev)
    db.commit()
    publish(ev, publisher)
    db.commit()
    return {"id": ev.id, "event_type": ev.event_type, "counts_as_listen": ev.counts_as_listen,
            "published": ev.published}


@app.get("/history")
def my_history(page: int = Query(default=1, ge=1), page_size: int = Query(default=20, ge=1, le=100),
               only_listens: bool = False, user: CurrentUser = Depends(get_current_user),
               db: Session = Depends(get_db), catalog: CatalogClient = Depends(get_catalog)):
    stmt = select(ListeningEvent).where(ListeningEvent.user_id == user.id)
    if only_listens:
        stmt = stmt.where(ListeningEvent.counts_as_listen.is_(True))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(db.scalars(stmt.order_by(ListeningEvent.id.desc()).offset((page - 1) * page_size)
                           .limit(page_size)))
    try:
        tracks = catalog.get_tracks({r.track_id for r in rows})
    except ServiceUnavailable:
        tracks = {}
    items = [{"id": r.id, "track_id": r.track_id, "event_type": r.event_type,
              "counts_as_listen": r.counts_as_listen, "position_sec": r.position_sec,
              "duration_sec": r.duration_sec, "created_at": r.created_at, "track": tracks.get(r.track_id)}
             for r in rows]
    return {"items": items, "total": total, "page": page, "page_size": page_size,
            "pages": max(1, math.ceil(total / page_size))}


@app.get("/history/stats")
def my_stats(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    base = select(func.count(ListeningEvent.id)).where(ListeningEvent.user_id == user.id)
    return {
        "started": db.scalar(base.where(ListeningEvent.event_type == "started")) or 0,
        "completed_listens": db.scalar(base.where(ListeningEvent.counts_as_listen.is_(True))) or 0,
        "skipped": db.scalar(base.where(ListeningEvent.event_type == "skipped")) or 0,
        "unique_tracks": db.scalar(select(func.count(distinct(ListeningEvent.track_id)))
                                   .where(ListeningEvent.user_id == user.id)) or 0,
        "pending_outbox": db.scalar(base.where(ListeningEvent.published.is_(False))) or 0,
    }
