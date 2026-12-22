"""Azuriranje korisnickog profila ukusa iz događaja slušanja (consumer reda recommendation.listening)."""
import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from fincommon.clients import CatalogClient, ServiceUnavailable

from .models import ProcessedEvent, TrackPopularity, UserArtistAffinity, UserGenreAffinity, UserTrackStat

log = logging.getLogger("recommendation.profile")

# tezine: stvarno odslušan zapis je jak signal, početak slab, preskakanje negativan
WEIGHTS = {"started": 0.2, "completed": 1.0, "completed_partial": 0.3, "skipped": -0.5}
POPULARITY = {"started": 0.1, "completed": 1.0, "completed_partial": 0.3, "skipped": -0.2}
MIN_SCORE = -3.0


def event_kind(payload: dict) -> str:
    kind = payload.get("event_type")
    if kind == "completed" and not payload.get("counts_as_listen"):
        return "completed_partial"
    return kind


def _bump(db: Session, model, key: dict, delta: float):
    row = db.get(model, tuple(key.values()))
    if row is None:
        row = model(**key, score=0.0)
        db.add(row)
    row.score = max(MIN_SCORE, (row.score or 0.0) + delta)


def apply_event(db: Session, event: dict, catalog: CatalogClient) -> str:
    event_id = event.get("event_id")
    if event_id and db.get(ProcessedEvent, event_id):
        return "duplicate"
    p = event.get("payload", {})
    kind = event_kind(p)
    if kind not in WEIGHTS:
        return "ignored"
    user_id, track_id = int(p["user_id"]), int(p["track_id"])

    stat = db.get(UserTrackStat, (user_id, track_id)) or UserTrackStat(user_id=user_id, track_id=track_id,
                                                                       starts=0, completes=0, skips=0)
    db.add(stat)
    pop = db.get(TrackPopularity, track_id) or TrackPopularity(track_id=track_id, starts=0, completes=0, skips=0,
                                                               score=0.0)
    db.add(pop)
    if kind == "started":
        stat.starts += 1
        pop.starts += 1
    elif kind == "completed":
        stat.completes += 1
        pop.completes += 1
    elif kind == "skipped":
        stat.skips += 1
        pop.skips += 1
    stat.last_at = datetime.now(timezone.utc)
    pop.score = (pop.score or 0.0) + POPULARITY[kind]

    try:
        track = catalog.get_tracks([track_id]).get(track_id)
    except ServiceUnavailable:
        track = None
        log.warning("Katalog nedostupan - profil žanra/izvođača nije azuriran za %s", track_id)
    if track:
        w = WEIGHTS[kind]
        if track.get("genre"):
            _bump(db, UserGenreAffinity, {"user_id": user_id, "genre": track["genre"]}, w)
        for artist in track.get("artists") or []:
            _bump(db, UserArtistAffinity, {"user_id": user_id, "artist": artist}, w)
    if event_id:
        db.add(ProcessedEvent(event_id=event_id))
    db.commit()
    return kind


def handle_event(event: dict, session_factory, catalog_factory=CatalogClient) -> str:  # pragma: no cover
    with session_factory() as db:
        return apply_event(db, event, catalog_factory())
