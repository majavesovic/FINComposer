import random

from fincommon.clients import CatalogClient

from app.clients import PlaylistClient, get_catalog, get_playlists
from app.mood import build_mood_playlist, detect_mood
from app.profile import apply_event

from .conftest import FakeCatalog, auth


def test_default_clients():
    assert isinstance(get_catalog(), CatalogClient) and isinstance(get_playlists(), PlaylistClient)


def test_playlist_client_unavailable():
    import pytest
    from fincommon.clients import ServiceUnavailable
    with pytest.raises(ServiceUnavailable):
        PlaylistClient("http://127.0.0.1:9").similarity_data(1)


def test_detect_mood():
    assert detect_mood("srećna sam") == "happy"
    assert detect_mood("Srećan sam danas!") == "happy"
    assert detect_mood("тужан сам") == "sad"
    assert detect_mood("I'm so sad and lonely") == "sad"
    assert detect_mood("treba mi energija za trening") == "energetic"
    assert detect_mood("calm") == "calm"
    assert detect_mood("zaljubljen sam") == "romantic"
    assert detect_mood("učim za ispit, treba mi fokus") == "focused"
    assert detect_mood("ljut sam") == "angry"
    assert detect_mood("banana") is None
    assert detect_mood("") is None


def test_build_mood_playlist(db, catalog):
    r = build_mood_playlist(db, 1, "sad", catalog, 10, random.Random(1))
    assert r["mood"] == "sad" and len(r["items"]) == 10
    assert {i["track"]["genre"] for i in r["items"]} <= {"Blues", "Classical", "Ambient"}
    assert r["name"].startswith("Tužno")


def test_mood_uses_personal_taste(db, catalog):
    for t in (8, 16, 24):  # Pop
        apply_event(db, {"payload": {"user_id": 1, "track_id": t, "event_type": "completed",
                                     "counts_as_listen": True}}, catalog)
    r = build_mood_playlist(db, 1, "happy", catalog, 5, random.Random(2))
    assert r["items"][0]["track"]["genre"] == "Pop" and "ukusu" in r["items"][0]["reason"]


def test_mood_fallback_when_no_genre(db):
    cat = FakeCatalog(n=10)
    for t in cat.tracks.values():
        t["genre"] = "Polka"
    r = build_mood_playlist(db, 1, "sad", cat, 5)
    assert len(r["items"]) == 5 and "nema zapisa" in r["explanation"]


def test_endpoints(client, catalog):
    assert client.get("/health").status_code == 200
    assert client.get("/recommendations").status_code == 401
    r = client.get("/recommendations?limit=5", headers=auth()).json()
    assert r["strategy"] == "cold_start" and len(r["items"]) == 5
    moods = client.get("/recommendations/moods", headers=auth()).json()
    assert {m["key"] for m in moods} >= {"happy", "sad"}
    r = client.post("/recommendations/mood", json={"mood": "srećan sam", "limit": 6}, headers=auth())
    assert r.status_code == 200 and r.json()["mood"] == "happy" and len(r.json()["items"]) == 6
    r = client.post("/recommendations/mood", json={"mood": "xyz"}, headers=auth())
    assert r.status_code == 422 and "supported" in r.json()["detail"]
    prof = client.get("/recommendations/profile", headers=auth()).json()
    assert prof["genres"] == [] and prof["tracks_completed"] == 0


def test_profile_endpoint_after_events(client, catalog, db):
    apply_event(db, {"payload": {"user_id": 1, "track_id": 3, "event_type": "completed",
                                 "counts_as_listen": True}}, catalog)
    prof = client.get("/recommendations/profile", headers=auth()).json()
    assert prof["genres"][0] == {"genre": "Blues", "score": 1.0} and prof["tracks_completed"] == 1


def test_catalog_down(client, catalog):
    catalog.down = True
    assert client.get("/recommendations", headers=auth()).status_code == 503
    assert client.post("/recommendations/mood", json={"mood": "happy"}, headers=auth()).status_code == 503
