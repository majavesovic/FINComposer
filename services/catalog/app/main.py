"""catalog-service: katalog metapodataka, pretraga, strimovanje i indeksiranje novih zapisa."""
import logging
import math
import os
from contextlib import asynccontextmanager
from typing import Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from fincommon.db import wait_for_db
from fincommon.events import EventConsumer
from fincommon.security import CurrentUser, get_current_user, get_user_header_or_query, get_user_or_internal

from .db import Base, SessionLocal, engine, get_db
from .indexer import handle_event, upsert_track
from .models import Album, Artist, Genre, Track
from .schemas import CandidatesIn, IdsIn, IngestedTrack, SearchPage, TrackOut
from .streaming import resolve_audio_path, stream_file
from .text import like_pattern, normalize

log = logging.getLogger("catalog-service")
logging.basicConfig(level=logging.INFO)

TARGET_TRACKS = int(os.getenv("TARGET_TRACKS", "10000"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    wait_for_db(engine)
    Base.metadata.create_all(engine)
    consumer = None
    if os.getenv("RABBITMQ_URL"):  # pragma: no cover - integraciono
        consumer = EventConsumer("catalog.track-ingested", ["track.ingested"],
                                 lambda ev: handle_event(ev, SessionLocal))
        consumer.start()
    yield
    if consumer:  # pragma: no cover
        consumer.stop()


app = FastAPI(title="FINComposer catalog-service", version="1.0.0", lifespan=lifespan)


def to_out(t: Track) -> TrackOut:
    names = [a.name for a in t.artists]
    return TrackOut(
        id=t.id, title=t.title, artists=names, artist=", ".join(names) or "Nepoznat izvođač",
        album=t.album.title if t.album else None, genre=t.genre.name if t.genre else None,
        duration=t.duration, year=t.year, source=t.source, source_url=t.source_url, license=t.license,
        available=t.is_available, stream_url=f"/api/catalog/tracks/{t.id}/stream",
    )


@app.get("/health")
def health():
    return {"status": "ok", "service": "catalog"}


@app.get("/catalog/search", response_model=SearchPage)
def search(q: Optional[str] = Query(default=None, max_length=200),
           field: Literal["all", "title", "artist", "album", "genre"] = "all",
           genre: Optional[str] = None,
           sort: Literal["title", "year", "newest"] = "title",
           page: int = Query(default=1, ge=1),
           page_size: int = Query(default=20, ge=1, le=100),
           user: CurrentUser = Depends(get_current_user),
           db: Session = Depends(get_db)):
    """Pretraga po naslovu, izvođaču, albumu i žanru uz paginaciju."""
    stmt = select(Track.id).outerjoin(Album, Track.album_id == Album.id).outerjoin(Genre, Track.genre_id == Genre.id)
    conds = []
    if q and normalize(q):
        pattern = like_pattern(q)
        options = {
            "title": Track.title_norm.like(pattern, escape="\\"),
            "artist": Track.artists.any(Artist.name_norm.like(pattern, escape="\\")),
            "album": Album.title_norm.like(pattern, escape="\\"),
            "genre": Genre.name_norm.like(pattern, escape="\\"),
        }
        conds.append(or_(*options.values()) if field == "all" else options[field])
    if genre:
        conds.append(Genre.name_norm == normalize(genre))
    if conds:
        stmt = stmt.where(*conds)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    order = {"title": (Track.title_norm, Track.id), "year": (Track.year.desc(), Track.id),
             "newest": (Track.id.desc(),)}[sort]
    ids = list(db.scalars(stmt.order_by(*order).offset((page - 1) * page_size).limit(page_size)))
    tracks = {t.id: t for t in db.scalars(select(Track).where(Track.id.in_(ids)))} if ids else {}
    return SearchPage(items=[to_out(tracks[i]) for i in ids if i in tracks], total=total, page=page,
                      page_size=page_size, pages=max(1, math.ceil(total / page_size)))


@app.get("/catalog/tracks/{track_id}", response_model=TrackOut)
def get_track(track_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    t = db.get(Track, track_id)
    if not t:
        raise HTTPException(404, "Audio zapis ne postoji")
    return to_out(t)


@app.get("/catalog/tracks/{track_id}/stream")
def stream(track_id: int, request: Request, user: CurrentUser = Depends(get_user_header_or_query),
           db: Session = Depends(get_db)):
    t = db.get(Track, track_id)
    if not t:
        raise HTTPException(404, "Audio zapis ne postoji")
    path = resolve_audio_path(t.file_path)
    if not path.is_file() or path.stat().st_size == 0:
        if t.is_available:
            t.is_available = False
            db.commit()
        raise HTTPException(404, "Audio datoteka trenutno nije dostupna")
    if not t.is_available:
        t.is_available = True
        db.commit()
    return stream_file(path, request)


@app.get("/catalog/genres")
def genres(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(select(Genre.name, func.count(Track.id)).join(Track, Track.genre_id == Genre.id)
                      .group_by(Genre.id, Genre.name).order_by(func.count(Track.id).desc(), Genre.name))
    return [{"name": n, "count": c} for n, c in rows]


@app.get("/catalog/stats")
def stats(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    """Rezultat ingestion postupka: koliko zapisa je u katalogu i odakle."""
    total = db.scalar(select(func.count(Track.id))) or 0
    by_source = {s: c for s, c in db.execute(select(Track.source, func.count(Track.id)).group_by(Track.source))}
    return {
        "tracks": total,
        "available": db.scalar(select(func.count(Track.id)).where(Track.is_available.is_(True))) or 0,
        "artists": db.scalar(select(func.count(Artist.id))) or 0,
        "albums": db.scalar(select(func.count(Album.id))) or 0,
        "genres": db.scalar(select(func.count(Genre.id))) or 0,
        "total_bytes": int(db.scalar(select(func.coalesce(func.sum(Track.file_size), 0))) or 0),
        "total_duration_sec": float(db.scalar(select(func.coalesce(func.sum(Track.duration), 0))) or 0),
        "by_source": by_source,
        "target": TARGET_TRACKS,
        "target_progress": round(min(total / TARGET_TRACKS, 1.0) * 100, 2) if TARGET_TRACKS else 100.0,
    }


# ---------------- interni endpointi (servis-servis) ----------------

@app.post("/catalog/internal/tracks", response_model=list[TrackOut])
def tracks_batch(data: IdsIn, caller: Optional[CurrentUser] = Depends(get_user_or_internal),
                 db: Session = Depends(get_db)):
    if not data.ids:
        return []
    found = {t.id: t for t in db.scalars(select(Track).where(Track.id.in_(data.ids)))}
    return [to_out(found[i]) for i in data.ids if i in found]


@app.post("/catalog/internal/candidates", response_model=list[TrackOut])
def candidates(data: CandidatesIn, caller: Optional[CurrentUser] = Depends(get_user_or_internal),
               db: Session = Depends(get_db)):
    """Nasumični dostupni zapisi iz zadatih žanrova/izvođača (za preporuke i mood plejliste)."""
    stmt = select(Track).outerjoin(Genre, Track.genre_id == Genre.id).where(Track.is_available.is_(True))
    conds = []
    if data.genres:
        conds.append(Genre.name_norm.in_([normalize(g) for g in data.genres]))
    if data.artists:
        conds.append(Track.artists.any(Artist.name_norm.in_([normalize(a) for a in data.artists])))
    if conds:
        stmt = stmt.where(or_(*conds))
    if data.exclude:
        stmt = stmt.where(Track.id.not_in(data.exclude))
    return [to_out(t) for t in db.scalars(stmt.order_by(func.random()).limit(data.limit))]


@app.post("/catalog/internal/index", status_code=201)
def index_track(data: IngestedTrack, caller: Optional[CurrentUser] = Depends(get_user_or_internal),
                db: Session = Depends(get_db)):
    """Sinhrona alternativa dogadjaju track.ingested (koristi se kad broker nije dostupan)."""
    if caller is not None and not caller.is_admin:
        raise HTTPException(403, "Samo servis ili administrator može da indeksira zapise")
    status, track = upsert_track(db, data)
    return {"status": status, "id": track.id if track else None}
