"""Objasnjiva strategija preporuka (bez ML-a).

1. Profil ukusa: tezine žanrova i izvođača iz istorije slušanja (completed=+1, started=+0.2,
   skipped=-0.5) + signal iz licnih plejlisti (svaki zapis u plejlisti: žanr +0.5, izvođač +0.3).
2. Kandidati po sadrzaju: nasumični dostupni zapisi iz top žanrova/izvođača;
   skor = 0.6 * norm(žanr) + 0.4 * norm(izvođač) + 0.1 * norm(popularnost).
3. Sličnost plejlisti: Jaccard(J) izmedju skupa zapisa korisnika i svake javne plejliste;
   zapisi iz sličnih plejlisti koje korisnik nema dobijaju +2.0 * J.
4. Iskljucuju se već odslušani zapisi i zapisi iz korisnikovih plejlisti; najvise 2 po izvođaču.
5. Cold start (nema istorije ni plejlisti): najpopularniji zapisi među svim korisnicima,
   dopunjeni raznovrsnim zapisima iz različitih žanrova.
"""
from __future__ import annotations

import logging
from collections import Counter, defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from fincommon.clients import CatalogClient, ServiceUnavailable

from .clients import PlaylistClient
from .models import TrackPopularity, UserArtistAffinity, UserGenreAffinity, UserTrackStat

log = logging.getLogger("recommendation.engine")
MAX_PER_ARTIST = 2
PLAYLIST_GENRE_WEIGHT = 0.5
PLAYLIST_ARTIST_WEIGHT = 0.3
SIMILARITY_WEIGHT = 2.0


def _norm(values: dict) -> dict:
    top = max((v for v in values.values() if v > 0), default=0)
    return {k: (v / top if top and v > 0 else 0.0) for k, v in values.items()}


def user_profile(db: Session, user_id: int) -> dict:
    genres = {r.genre: r.score for r in db.scalars(select(UserGenreAffinity).where(
        UserGenreAffinity.user_id == user_id))}
    artists = {r.artist: r.score for r in db.scalars(select(UserArtistAffinity).where(
        UserArtistAffinity.user_id == user_id))}
    stats = list(db.scalars(select(UserTrackStat).where(UserTrackStat.user_id == user_id)))
    return {"genres": genres, "artists": artists, "stats": stats}


def popular_tracks(db: Session, limit: int, exclude: set[int]) -> list[tuple[int, TrackPopularity]]:
    rows = db.scalars(select(TrackPopularity).where(TrackPopularity.score > 0)
                      .order_by(TrackPopularity.score.desc(), TrackPopularity.track_id).limit(limit + len(exclude)))
    return [(r.track_id, r) for r in rows if r.track_id not in exclude][:limit]


def _diverse(items: list[dict], limit: int) -> list[dict]:
    per_artist: Counter = Counter()
    out, seen = [], set()
    for it in items:
        t = it["track"]
        artist = t.get("artist") or "?"
        if t["id"] in seen or per_artist[artist] >= MAX_PER_ARTIST or not t.get("available", True):
            continue
        per_artist[artist] += 1
        seen.add(t["id"])
        out.append(it)
        if len(out) >= limit:
            break
    return out


def cold_start(db: Session, catalog: CatalogClient, limit: int, exclude: set[int]) -> list[dict]:
    items = []
    pop = popular_tracks(db, limit * 2, exclude)
    if pop:
        meta = catalog.get_tracks([tid for tid, _ in pop])
        for tid, row in pop:
            if tid in meta:
                items.append({"track": meta[tid], "score": round(row.score, 3),
                              "reason": f"Popularno među korisnicima ({row.completes} odslušanih)"})
    chosen = _diverse(items, limit)
    if len(chosen) < limit:
        taken = exclude | {i["track"]["id"] for i in chosen}
        pool = catalog.candidates(exclude=list(taken), limit=max(limit * 4, 40))
        by_genre: dict[str, list] = defaultdict(list)
        for t in pool:
            by_genre[t.get("genre") or "Ostalo"].append(t)
        fill = []
        while any(by_genre.values()):  # round-robin po zanrovima radi raznovrsnosti
            for g in list(by_genre):
                if by_genre[g]:
                    fill.append({"track": by_genre[g].pop(0), "score": 0.0,
                                 "reason": f"Istražite žanr {g}"})
        chosen = _diverse(chosen + fill, limit)
    return chosen


def recommend(db: Session, user_id: int, catalog: CatalogClient, playlists: PlaylistClient,
              limit: int = 20) -> dict:
    prof = user_profile(db, user_id)
    genre_aff = dict(prof["genres"])
    artist_aff = dict(prof["artists"])
    listened = {s.track_id for s in prof["stats"] if s.completes > 0}

    try:
        sim = playlists.similarity_data(user_id)
    except ServiceUnavailable:
        log.warning("playlist-service nedostupan - preporuke bez slicnosti plejlisti")
        sim = {"own": [], "public": []}
    own_tracks = {tid for p in sim.get("own", []) for tid in p["track_ids"]}

    if own_tracks:  # lične plejliste su takodje signal ukusa (pomaze kod cold-start-a)
        sample = list(own_tracks)[:300]
        for t in catalog.get_tracks(sample).values():
            if t.get("genre"):
                genre_aff[t["genre"]] = genre_aff.get(t["genre"], 0) + PLAYLIST_GENRE_WEIGHT
            for a in t.get("artists") or []:
                artist_aff[a] = artist_aff.get(a, 0) + PLAYLIST_ARTIST_WEIGHT

    exclude = listened | own_tracks
    has_signal = any(v > 0 for v in genre_aff.values()) or bool(own_tracks)
    top_genres = sorted([g for g, v in genre_aff.items() if v > 0], key=lambda g: -genre_aff[g])[:4]
    top_artists = sorted([a for a, v in artist_aff.items() if v > 0], key=lambda a: -artist_aff[a])[:5]
    profile_out = {"top_genres": [{"genre": g, "score": round(genre_aff[g], 2)} for g in top_genres],
                   "top_artists": [{"artist": a, "score": round(artist_aff[a], 2)} for a in top_artists],
                   "listened_tracks": len(listened), "playlist_tracks": len(own_tracks)}

    if not has_signal:
        items = cold_start(db, catalog, limit, exclude)
        return {"strategy": "cold_start", "profile": profile_out, "items": items,
                "explanation": "Još nemate istoriju slušanja ni plejliste, pa preporučujemo najpopularnije "
                               "zapise i raznovrsne žanrove. Preporuke postaju lične čim odslušate nekoliko "
                               "pesama ili napravite plejlistu."}

    g_norm, a_norm = _norm(genre_aff), _norm(artist_aff)
    pop_rows = {r.track_id: r.score for r in db.scalars(select(TrackPopularity))}
    p_norm = _norm(pop_rows)
    scored: dict[int, dict] = {}

    for t in catalog.candidates(genres=top_genres, artists=top_artists, exclude=list(exclude), limit=150):
        g = g_norm.get(t.get("genre") or "", 0.0)
        best_artist = max(t.get("artists") or [""], key=lambda a: a_norm.get(a, 0.0))
        a = a_norm.get(best_artist, 0.0)
        score = 0.6 * g + 0.4 * a + 0.1 * p_norm.get(t["id"], 0.0)
        reason = (f"Zato što slušate izvođača {best_artist}" if a >= g and a > 0
                  else f"Zato što volite žanr {t.get('genre')}")
        scored[t["id"]] = {"track": t, "score": score, "reason": reason}

    sim_scores: dict[int, tuple[float, str]] = {}
    if own_tracks:
        for p in sim.get("public", []):
            other = set(p["track_ids"])
            inter = len(own_tracks & other)
            if not inter:
                continue
            jac = inter / len(own_tracks | other)
            for tid in other - exclude:
                prev = sim_scores.get(tid, (0.0, ""))
                bonus = prev[0] + SIMILARITY_WEIGHT * jac
                name = p["name"] if SIMILARITY_WEIGHT * jac >= prev[0] - 1e-9 else prev[1]
                sim_scores[tid] = (bonus, name)
    if sim_scores:
        missing = [tid for tid in sim_scores if tid not in scored]
        meta = catalog.get_tracks(missing) if missing else {}
        for tid, (bonus, name) in sim_scores.items():
            entry = scored.get(tid) or ({"track": meta[tid], "score": 0.0, "reason": ""} if tid in meta else None)
            if not entry:
                continue
            entry["score"] += bonus
            entry["reason"] = f"Nalazi se u sličnoj javnoj plejlisti „{name}“"
            scored[tid] = entry

    ranked = sorted(scored.values(), key=lambda x: (-x["score"], x["track"]["id"]))
    items = _diverse(ranked, limit)
    if len(items) < limit:
        items = _diverse(items + cold_start(db, catalog, limit, exclude | {i["track"]["id"] for i in items}),
                         limit)
    for it in items:
        it["score"] = round(it["score"], 3)
    return {"strategy": "personalized", "profile": profile_out, "items": items,
            "explanation": "Preporuke su izračunate iz vaših omiljenih žanrova i izvođača (istorija slušanja "
                           "i plejliste) i iz javnih plejlisti koje dele zapise sa vašim plejlistama."}
