"""Upis novoprikupljenih zapisa u katalog (obrada događaja track.ingested)."""
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Album, Artist, Genre, Track
from .schemas import IngestedTrack
from .text import normalize

log = logging.getLogger("catalog.indexer")


def _artist(db: Session, name: str) -> Artist:
    key = normalize(name)
    obj = db.scalar(select(Artist).where(Artist.name_norm == key))
    if not obj:
        obj = Artist(name=name.strip(), name_norm=key)
        db.add(obj)
        db.flush()
    return obj


def _genre(db: Session, name: str | None) -> Genre | None:
    if not name or not normalize(name):
        return None
    key = normalize(name)
    obj = db.scalar(select(Genre).where(Genre.name_norm == key))
    if not obj:
        obj = Genre(name=name.strip(), name_norm=key)
        db.add(obj)
        db.flush()
    return obj


def _album(db: Session, title: str | None, artist: Artist | None, year: int | None) -> Album | None:
    if not title or not normalize(title):
        return None
    key = normalize(title)
    artist_id = artist.id if artist else None
    obj = db.scalar(select(Album).where(Album.title_norm == key, Album.artist_id.is_(artist_id) if artist_id is None
                                        else Album.artist_id == artist_id))
    if not obj:
        obj = Album(title=title.strip(), title_norm=key, artist_id=artist_id, year=year)
        db.add(obj)
        db.flush()
    return obj


def upsert_track(db: Session, data: IngestedTrack) -> tuple[str, Track | None]:
    """Vraca ('created'|'updated'|'duplicate', track). Idempotentno za isti (source, source_id)."""
    track = db.scalar(select(Track).where(Track.source == data.source, Track.source_id == data.source_id))
    if track is None and data.checksum:
        dup = db.scalar(select(Track).where(Track.checksum == data.checksum))
        if dup:
            return "duplicate", dup
    names = [a for a in (data.artists or []) if a and a.strip()] or ["Nepoznat izvođač"]
    artists = []
    for n in names:
        a = _artist(db, n)
        if a not in artists:
            artists.append(a)
    genre = _genre(db, data.genre)
    album = _album(db, data.album, artists[0], data.year)
    status = "updated" if track else "created"
    if track is None:
        track = Track(source=data.source, source_id=data.source_id)
        db.add(track)
    track.title = data.title.strip() or "Bez naslova"
    track.title_norm = normalize(track.title)
    track.album = album
    track.genre = genre
    track.duration = data.duration
    track.year = data.year
    track.source_url = data.source_url
    track.license = data.license
    track.file_path = data.file_path
    track.file_size = data.file_size
    track.checksum = data.checksum
    track.is_available = True
    track.artists = artists
    db.commit()
    return status, track


def handle_event(event: dict, session_factory) -> str:
    if event.get("type") != "track.ingested":
        return "ignored"
    data = IngestedTrack.model_validate(event["payload"])
    with session_factory() as db:
        status, track = upsert_track(db, data)
        log.info("track.ingested %s/%s -> %s (id=%s)", data.source, data.source_id, status,
                 track.id if track else None)
        return status
