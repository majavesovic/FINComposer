from app.engine import recommend
from app.models import TrackPopularity, UserArtistAffinity, UserGenreAffinity, UserTrackStat
from app.profile import apply_event, event_kind

from .conftest import FakeCatalog, FakePlaylists


def ev(track, kind, user=1, counts=True, eid=None):
    return {"event_id": eid, "type": f"listening.{kind}",
            "payload": {"user_id": user, "track_id": track, "event_type": kind, "counts_as_listen": counts}}


def test_event_kind():
    assert event_kind({"event_type": "completed", "counts_as_listen": False}) == "completed_partial"
    assert event_kind({"event_type": "completed", "counts_as_listen": True}) == "completed"


def test_apply_event_updates_profile(db, catalog):
    # zapis 3 = Blues, Artist 3
    assert apply_event(db, ev(3, "started", eid="a"), catalog) == "started"
    assert apply_event(db, ev(3, "completed", eid="b"), catalog) == "completed"
    assert apply_event(db, ev(3, "completed", eid="b"), catalog) == "duplicate"
    assert db.get(UserGenreAffinity, (1, "Blues")).score == 1.2
    assert db.get(UserArtistAffinity, (1, "Artist 3")).score == 1.2
    stat = db.get(UserTrackStat, (1, 3))
    assert (stat.starts, stat.completes, stat.skips) == (1, 1, 0)
    apply_event(db, ev(11, "skipped"), catalog)  # 11 = Blues? 11%8=3 -> Blues
    assert db.get(UserGenreAffinity, (1, "Blues")).score == 0.7
    assert db.get(TrackPopularity, 11).skips == 1
    assert apply_event(db, {"payload": {"event_type": "liked", "user_id": 1, "track_id": 1}}, catalog) == "ignored"


def test_partial_completion_is_weak_signal(db, catalog):
    apply_event(db, ev(1, "completed", counts=False), catalog)
    assert db.get(UserGenreAffinity, (1, "Rock")).score == 0.3


def test_apply_event_catalog_down(db, catalog):
    catalog.down = True
    apply_event(db, ev(5, "completed"), catalog)
    assert db.get(UserTrackStat, (1, 5)).completes == 1
    assert db.query(UserGenreAffinity).count() == 0


def test_cold_start_without_popularity(db, catalog, playlists):
    r = recommend(db, 1, catalog, playlists, limit=10)
    assert r["strategy"] == "cold_start" and len(r["items"]) == 10
    genres = {i["track"]["genre"] for i in r["items"]}
    assert len(genres) >= 5  # raznovrsni žanrovi
    assert all(i["reason"].startswith("Istražite žanr") for i in r["items"])


def test_cold_start_uses_global_popularity(db, catalog, playlists):
    for _ in range(3):
        apply_event(db, ev(7, "completed", user=2), catalog)
    apply_event(db, ev(8, "completed", user=3), catalog)
    r = recommend(db, 1, catalog, playlists, limit=5)
    assert r["strategy"] == "cold_start"
    assert [i["track"]["id"] for i in r["items"][:2]] == [7, 8]
    assert "Popularno" in r["items"][0]["reason"]


def test_personalized_from_history(db, catalog, playlists):
    for t in (3, 11, 19):  # Blues, Artist 3/1/9
        apply_event(db, ev(t, "completed"), catalog)
    r = recommend(db, 1, catalog, playlists, limit=10)
    assert r["strategy"] == "personalized"
    assert r["profile"]["top_genres"][0]["genre"] == "Blues"
    ids = [i["track"]["id"] for i in r["items"]]
    assert not {3, 11, 19} & set(ids)  # odslušani se ne preporucuju ponovo
    top = r["items"][0]
    assert top["track"]["genre"] == "Blues" and ("Blues" in top["reason"] or "izvođača" in top["reason"])
    from collections import Counter
    assert max(Counter(i["track"]["artist"] for i in r["items"]).values()) <= 2
    assert len(ids) == 10


def test_playlist_similarity(db, catalog, playlists):
    playlists.data = {
        "own": [{"id": 1, "name": "Moja", "owner_id": 1, "track_ids": [1, 2]}],
        "public": [{"id": 2, "name": "Anina", "owner_id": 2, "track_ids": [1, 2, 77]},
                   {"id": 3, "name": "Nepovezana", "owner_id": 3, "track_ids": [50, 51]}],
    }
    r = recommend(db, 1, catalog, playlists, limit=10)
    assert r["strategy"] == "personalized"
    first = r["items"][0]
    assert first["track"]["id"] == 77 and "Anina" in first["reason"]
    ids = {i["track"]["id"] for i in r["items"]}
    assert not {1, 2} & ids and r["profile"]["playlist_tracks"] == 2


def test_playlist_service_down_falls_back(db, catalog, playlists):
    playlists.down = True
    assert recommend(db, 1, catalog, playlists, limit=5)["strategy"] == "cold_start"


def test_fill_when_few_candidates(db, playlists):
    small = FakeCatalog(n=12)
    apply_event(db, ev(3, "completed"), small)
    r = recommend(db, 1, small, playlists, limit=8)
    assert len(r["items"]) == 8
