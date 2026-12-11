"""playlist-service: lične plejliste, stavke, redosled i pravila pristupa.

Pravila (dokumentovano i u README):
* privatnu plejlistu vidi i menja samo vlasnik (ili administrator); javnu mogu da vide svi prijavljeni;
* dodavanje nepostojeceg zapisa -> 404; ponovno dodavanje istog zapisa -> 409 (bez duplikata);
* promena redosleda mora da sadrzi tacno iste zapise (permutacija) inace 422;
* pustanje prazne plejliste vraca 200 sa praznom listom i porukom "Plejlista je prazna".
"""
import logging
import os
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from fincommon.clients import CatalogClient, ServiceUnavailable
from fincommon.db import wait_for_db
from fincommon.security import CurrentUser, get_current_user, require_internal

from .db import Base, engine, get_db
from .models import Playlist, PlaylistItem
from .schemas import AddTrack, AddTracks, PlaylistDetail, PlaylistIn, PlaylistOut, PlaylistUpdate, Reorder

log = logging.getLogger("playlist-service")
logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    wait_for_db(engine)
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="FINComposer playlist-service", version="1.0.0", lifespan=lifespan)


def get_catalog() -> CatalogClient:
    return CatalogClient()


def catalog_tracks(catalog: CatalogClient, ids: list[int]) -> dict[int, dict]:
    try:
        return catalog.get_tracks(ids)
    except ServiceUnavailable:
        raise HTTPException(503, "Katalog trenutno nije dostupan, pokušajte ponovo")


def summary(p: Playlist) -> PlaylistOut:
    return PlaylistOut(id=p.id, name=p.name, description=p.description, is_public=p.is_public,
                       owner_id=p.owner_id, owner_username=p.owner_username, track_count=len(p.items),
                       created_at=p.created_at, updated_at=p.updated_at)


def load(db: Session, playlist_id: int) -> Playlist:
    p = db.get(Playlist, playlist_id)
    if not p:
        raise HTTPException(404, "Plejlista ne postoji")
    return p


def can_view(p: Playlist, user: CurrentUser) -> bool:
    return p.is_public or p.owner_id == user.id or user.is_admin


def ensure_view(p: Playlist, user: CurrentUser) -> None:
    if not can_view(p, user):
        raise HTTPException(403, "Plejlista je privatna")


def ensure_owner(p: Playlist, user: CurrentUser) -> None:
    if p.owner_id != user.id and not user.is_admin:
        raise HTTPException(403, "Samo vlasnik može da menja plejlistu")


def renumber(p: Playlist) -> None:
    for i, item in enumerate(sorted(p.items, key=lambda x: x.position)):
        item.position = i


def detail(p: Playlist, user: CurrentUser, catalog: CatalogClient) -> PlaylistDetail:
    tracks = catalog_tracks(catalog, [i.track_id for i in p.items]) if p.items else {}
    items = []
    for i in p.items:
        t = tracks.get(i.track_id)
        items.append({"position": i.position, "track_id": i.track_id, "added_at": i.added_at, "track": t,
                      "available": bool(t and t.get("available", True))})
    return PlaylistDetail(**summary(p).model_dump(), items=items, is_owner=p.owner_id == user.id)


@app.get("/health")
def health():
    return {"status": "ok", "service": "playlist"}


@app.get("/playlists", response_model=list[PlaylistOut])
def my_playlists(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return [summary(p) for p in db.scalars(select(Playlist).where(Playlist.owner_id == user.id)
                                           .order_by(Playlist.updated_at.desc(), Playlist.id.desc()))]


@app.get("/playlists/public", response_model=list[PlaylistOut])
def public_playlists(q: Optional[str] = None, limit: int = Query(default=50, le=200),
                     user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Playlist).where(Playlist.is_public.is_(True))
    if q:
        stmt = stmt.where(func.lower(Playlist.name).contains(q.lower()))
    return [summary(p) for p in db.scalars(stmt.order_by(Playlist.updated_at.desc()).limit(limit))]


@app.post("/playlists", response_model=PlaylistOut, status_code=201)
def create(data: PlaylistIn, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    p = Playlist(owner_id=user.id, owner_username=user.username, name=data.name.strip(),
                 description=data.description, is_public=data.is_public)
    db.add(p)
    db.commit()
    db.refresh(p)
    return summary(p)


@app.get("/playlists/{playlist_id}", response_model=PlaylistDetail)
def get_playlist(playlist_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db),
                 catalog: CatalogClient = Depends(get_catalog)):
    p = load(db, playlist_id)
    ensure_view(p, user)
    return detail(p, user, catalog)


@app.put("/playlists/{playlist_id}", response_model=PlaylistOut)
def update(playlist_id: int, data: PlaylistUpdate, user: CurrentUser = Depends(get_current_user),
           db: Session = Depends(get_db)):
    p = load(db, playlist_id)
    ensure_owner(p, user)
    if data.name is not None:
        p.name = data.name.strip()
    if data.description is not None:
        p.description = data.description
    if data.is_public is not None:
        p.is_public = data.is_public
    db.commit()
    db.refresh(p)
    return summary(p)


@app.delete("/playlists/{playlist_id}", status_code=204)
def delete(playlist_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    p = load(db, playlist_id)
    ensure_owner(p, user)
    db.delete(p)
    db.commit()
    return Response(status_code=204)


@app.post("/playlists/{playlist_id}/tracks", response_model=PlaylistOut, status_code=201)
def add_track(playlist_id: int, data: AddTrack, user: CurrentUser = Depends(get_current_user),
              db: Session = Depends(get_db), catalog: CatalogClient = Depends(get_catalog)):
    p = load(db, playlist_id)
    ensure_owner(p, user)
    if any(i.track_id == data.track_id for i in p.items):
        raise HTTPException(409, "Zapis je već u plejlisti")
    if data.track_id not in catalog_tracks(catalog, [data.track_id]):
        raise HTTPException(404, "Audio zapis ne postoji u katalogu")
    p.items.append(PlaylistItem(track_id=data.track_id, position=len(p.items)))
    db.commit()
    db.refresh(p)
    return summary(p)


@app.post("/playlists/{playlist_id}/tracks/batch")
def add_tracks(playlist_id: int, data: AddTracks, user: CurrentUser = Depends(get_current_user),
               db: Session = Depends(get_db), catalog: CatalogClient = Depends(get_catalog)):
    """Dodaje više zapisa odjednom (npr. cuvanje mood plejliste); duplikati i nepostojeci se preskaču."""
    p = load(db, playlist_id)
    ensure_owner(p, user)
    existing = {i.track_id for i in p.items}
    found = catalog_tracks(catalog, list(dict.fromkeys(data.track_ids)))
    added, duplicates, missing = [], [], []
    for tid in dict.fromkeys(data.track_ids):
        if tid in existing:
            duplicates.append(tid)
        elif tid not in found:
            missing.append(tid)
        else:
            p.items.append(PlaylistItem(track_id=tid, position=len(p.items)))
            existing.add(tid)
            added.append(tid)
    db.commit()
    return {"added": added, "duplicates": duplicates, "missing": missing, "track_count": len(p.items)}


@app.delete("/playlists/{playlist_id}/tracks/{track_id}", status_code=204)
def remove_track(playlist_id: int, track_id: int, user: CurrentUser = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    p = load(db, playlist_id)
    ensure_owner(p, user)
    item = next((i for i in p.items if i.track_id == track_id), None)
    if not item:
        raise HTTPException(404, "Zapis nije u plejlisti")
    p.items.remove(item)
    renumber(p)
    db.commit()
    return Response(status_code=204)


@app.put("/playlists/{playlist_id}/tracks/order", response_model=PlaylistOut)
def reorder(playlist_id: int, data: Reorder, user: CurrentUser = Depends(get_current_user),
            db: Session = Depends(get_db)):
    p = load(db, playlist_id)
    ensure_owner(p, user)
    current = [i.track_id for i in p.items]
    if sorted(current) != sorted(data.track_ids) or len(set(data.track_ids)) != len(data.track_ids):
        raise HTTPException(422, "Novi redosled mora sadrzati tacno iste zapise kao plejlista")
    pos = {tid: n for n, tid in enumerate(data.track_ids)}
    for item in p.items:
        item.position = pos[item.track_id]
    db.commit()
    db.refresh(p)
    return summary(p)


@app.get("/playlists/{playlist_id}/play")
def play(playlist_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db),
         catalog: CatalogClient = Depends(get_catalog)):
    """Redosled za plejer; nedostupni zapisi se preskaču i prijavljuju."""
    p = load(db, playlist_id)
    ensure_view(p, user)
    if not p.items:
        return {"playlist_id": p.id, "name": p.name, "tracks": [], "skipped": [],
                "message": "Plejlista je prazna"}
    found = catalog_tracks(catalog, [i.track_id for i in p.items])
    tracks, skipped = [], []
    for i in p.items:
        t = found.get(i.track_id)
        if t and t.get("available", True):
            tracks.append(t)
        else:
            skipped.append(i.track_id)
    msg = None if not skipped else f"{len(skipped)} zapis(a) trenutno nije dostupno i biće preskočeno"
    return {"playlist_id": p.id, "name": p.name, "tracks": tracks, "skipped": skipped, "message": msg}


@app.get("/playlists/internal/similarity-data")
def similarity_data(user_id: int, _: bool = Depends(require_internal), db: Session = Depends(get_db)):
    """Za recommendation-service: plejliste korisnika i javne plejliste drugih korisnika."""
    def pack(p: Playlist):
        return {"id": p.id, "name": p.name, "owner_id": p.owner_id, "track_ids": [i.track_id for i in p.items]}
    own = [pack(p) for p in db.scalars(select(Playlist).where(Playlist.owner_id == user_id))]
    public = [pack(p) for p in db.scalars(select(Playlist).where(Playlist.is_public.is_(True),
                                                                Playlist.owner_id != user_id)
                                          .order_by(Playlist.updated_at.desc()).limit(int(
                                              os.getenv("SIMILARITY_MAX_PLAYLISTS", "2000"))))]
    return {"own": own, "public": public}
