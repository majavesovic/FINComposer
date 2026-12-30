"""recommendation-service: profil ukusa (iz asinhronih događaja slušanja), preporuke i mood plejliste."""
import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy.orm import Session

from fincommon.clients import CatalogClient, ServiceUnavailable
from fincommon.db import wait_for_db
from fincommon.events import EventConsumer
from fincommon.security import CurrentUser, get_current_user

from .clients import PlaylistClient, get_catalog, get_playlists
from .db import Base, SessionLocal, engine, get_db
from .engine import recommend, user_profile
from .mood import router as mood_router
from .profile import handle_event

log = logging.getLogger("recommendation-service")
logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    wait_for_db(engine)
    Base.metadata.create_all(engine)
    consumer = None
    if os.getenv("RABBITMQ_URL"):  # pragma: no cover - integraciono
        consumer = EventConsumer("recommendation.listening", ["listening.*"],
                                 lambda ev: handle_event(ev, SessionLocal))
        consumer.start()
    yield
    if consumer:  # pragma: no cover
        consumer.stop()


app = FastAPI(title="FINComposer recommendation-service", version="1.0.0", lifespan=lifespan)
app.include_router(mood_router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "recommendation"}


@app.get("/recommendations")
def recommendations(limit: int = Query(default=20, ge=1, le=50), user: CurrentUser = Depends(get_current_user),
                    db: Session = Depends(get_db), catalog: CatalogClient = Depends(get_catalog),
                    playlists: PlaylistClient = Depends(get_playlists)):
    try:
        return recommend(db, user.id, catalog, playlists, limit)
    except ServiceUnavailable:
        raise HTTPException(503, "Katalog trenutno nije dostupan")


@app.get("/recommendations/profile")
def profile(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    p = user_profile(db, user.id)
    return {
        "genres": sorted(({"genre": g, "score": round(s, 2)} for g, s in p["genres"].items()),
                         key=lambda x: -x["score"]),
        "artists": sorted(({"artist": a, "score": round(s, 2)} for a, s in p["artists"].items()),
                          key=lambda x: -x["score"])[:20],
        "tracks_started": sum(s.starts for s in p["stats"]),
        "tracks_completed": sum(s.completes for s in p["stats"]),
        "tracks_skipped": sum(s.skips for s in p["stats"]),
    }
