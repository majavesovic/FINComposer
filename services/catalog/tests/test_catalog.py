from app.db import SessionLocal
from app.indexer import handle_event, upsert_track
from app.schemas import IngestedTrack
from app.text import like_pattern, normalize

from .conftest import INTERNAL, add_track, auth


def test_normalize():
    assert normalize("  Noćna   VOŽNJA ") == "nocna voznja"
    assert normalize("Ђорђе") == "djordje"
    assert normalize(None) == ""
    assert like_pattern("50%_x") == "%50\\%\\_x%"


def test_health(client):
    assert client.get("/health").status_code == 200


def test_search_requires_login(client):
    assert client.get("/catalog/search?q=sunce").status_code == 401


def test_search_by_title(client):
    r = client.get("/catalog/search", params={"q": "nocna", "field": "title"}, headers=auth())
    body = r.json()
    assert r.status_code == 200 and body["total"] == 1
    item = body["items"][0]
    assert item["title"] == "Noćna vožnja" and item["artist"] == "Djordje Beat"
    assert item["stream_url"].endswith(f"/tracks/{item['id']}/stream")


def test_search_by_artist_album_genre(client):
    by_artist = client.get("/catalog/search", params={"q": "ana ras", "field": "artist"}, headers=auth()).json()
    assert by_artist["total"] == 2
    by_album = client.get("/catalog/search", params={"q": "leto", "field": "album"}, headers=auth()).json()
    assert by_album["total"] == 2
    by_genre = client.get("/catalog/search", params={"q": "blues", "field": "genre"}, headers=auth()).json()
    assert by_genre["total"] == 1
    all_fields = client.get("/catalog/search", params={"q": "blues"}, headers=auth()).json()
    assert all_fields["total"] == 1  # naslov "Plavi blues" i žanr Blues -> isti zapis


def test_search_genre_filter_and_pagination(client):
    r = client.get("/catalog/search", params={"page_size": 2, "page": 1}, headers=auth()).json()
    assert r["total"] == 5 and r["pages"] == 3 and len(r["items"]) == 2
    r3 = client.get("/catalog/search", params={"page_size": 2, "page": 3}, headers=auth()).json()
    assert len(r3["items"]) == 1
    pop = client.get("/catalog/search", params={"genre": "pop", "sort": "year"}, headers=auth()).json()
    assert [i["year"] for i in pop["items"]] == [2020, 2019]
    newest = client.get("/catalog/search", params={"sort": "newest"}, headers=auth()).json()
    assert newest["items"][0]["title"] == "Tiha jutra"


def test_search_no_results(client):
    r = client.get("/catalog/search", params={"q": "nepostoji"}, headers=auth()).json()
    assert r["total"] == 0 and r["items"] == [] and r["pages"] == 1


def test_get_track(client):
    assert client.get("/catalog/tracks/1", headers=auth()).json()["album"] == "Leto"
    assert client.get("/catalog/tracks/999", headers=auth()).status_code == 404


def test_stream_full_and_range(client):
    r = client.get("/catalog/tracks/1/stream", headers=auth())
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav"
    assert len(r.content) == 2052 and r.headers["accept-ranges"] == "bytes"
    r = client.get("/catalog/tracks/1/stream", headers={**auth(), "Range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.content) == 100
    assert r.headers["content-range"] == "bytes 0-99/2052"
    r = client.get("/catalog/tracks/1/stream", headers={**auth(), "Range": "bytes=-52"})
    assert r.status_code == 206 and len(r.content) == 52
    r = client.get("/catalog/tracks/1/stream", headers={**auth(), "Range": "bytes=5000-"})
    assert r.status_code == 416
    r = client.get("/catalog/tracks/1/stream", headers={**auth(), "Range": "bytes=abc-"})
    assert r.status_code == 416


def test_stream_with_query_token(client):
    from .conftest import token_for
    assert client.get(f"/catalog/tracks/1/stream?token={token_for()}").status_code == 200
    assert client.get("/catalog/tracks/1/stream").status_code == 401


def test_stream_missing_file_marks_unavailable(client):
    with SessionLocal() as db:
        t = add_track(db, 99, "Bez fajla", ["X"], None, None, None, write_file=False)
        tid = t.id
    r = client.get(f"/catalog/tracks/{tid}/stream", headers=auth())
    assert r.status_code == 404 and "nije dostupna" in r.json()["detail"]
    assert client.get(f"/catalog/tracks/{tid}", headers=auth()).json()["available"] is False
    assert client.get("/catalog/tracks/12345/stream", headers=auth()).status_code == 404


def test_stream_path_traversal_blocked(client):
    with SessionLocal() as db:
        t = upsert_track(db, IngestedTrack(source="x", source_id="evil", title="Evil",
                                           file_path="../../etc/passwd"))[1]
    assert client.get(f"/catalog/tracks/{t.id}/stream", headers=auth()).status_code == 400


def test_genres_and_stats(client):
    genres = client.get("/catalog/genres", headers=auth()).json()
    assert genres[0] == {"name": "Pop", "count": 2}
    stats = client.get("/catalog/stats", headers=auth()).json()
    assert stats["tracks"] == 5 and stats["artists"] == 4 and stats["genres"] == 4
    assert stats["by_source"] == {"test": 5} and stats["target"] == 10000


def test_internal_batch_preserves_order(client):
    r = client.post("/catalog/internal/tracks", json={"ids": [3, 1, 777]}, headers=INTERNAL)
    assert [t["id"] for t in r.json()] == [3, 1]
    assert client.post("/catalog/internal/tracks", json={"ids": []}, headers=INTERNAL).json() == []
    assert client.post("/catalog/internal/tracks", json={"ids": [1]}).status_code == 401
    assert client.post("/catalog/internal/tracks", json={"ids": [1]}, headers=auth()).status_code == 200


def test_internal_candidates(client):
    r = client.post("/catalog/internal/candidates", json={"genres": ["pop"], "exclude": [1]}, headers=INTERNAL)
    assert [t["id"] for t in r.json()] == [4]
    r = client.post("/catalog/internal/candidates", json={"artists": ["mika blues band"]}, headers=INTERNAL)
    assert [t["title"] for t in r.json()] == ["Plavi blues"]
    r = client.post("/catalog/internal/candidates", json={"limit": 3}, headers=INTERNAL)
    assert len(r.json()) == 3


def test_upsert_is_idempotent_and_detects_duplicates(client):
    data = IngestedTrack(source="test", source_id="1", title="Sunce i more (remaster)", artists=["Ana Ras"],
                         album="Leto", genre="pop", file_path="test/1.wav", checksum="sum1")
    with SessionLocal() as db:
        status, t = upsert_track(db, data)
        assert status == "updated" and t.id == 1 and t.title == "Sunce i more (remaster)"
        dup = IngestedTrack(source="other", source_id="abc", title="Kopija", file_path="x.wav", checksum="sum2")
        assert upsert_track(db, dup)[0] == "duplicate"
        anon = IngestedTrack(source="other", source_id="anon", title="  ", artists=[], file_path="y.wav")
        status, t = upsert_track(db, anon)
        assert status == "created" and t.title == "Bez naslova" and t.artists[0].name == "Nepoznat izvođač"
        assert t.album is None and t.genre is None


def test_handle_event(client):
    ev = {"type": "track.ingested", "payload": {"source": "demo", "source_id": "z1", "title": "Novi",
                                                "artists": ["Novi Bend"], "genre": "Rock", "file_path": "z.wav"}}
    assert handle_event(ev, SessionLocal) == "created"
    assert handle_event(ev, SessionLocal) == "updated"
    assert handle_event({"type": "other"}, SessionLocal) == "ignored"


def test_index_endpoint_permissions(client):
    payload = {"source": "demo", "source_id": "api1", "title": "API", "file_path": "a.wav"}
    assert client.post("/catalog/internal/index", json=payload, headers=auth()).status_code == 403
    r = client.post("/catalog/internal/index", json=payload, headers=INTERNAL)
    assert r.status_code == 201 and r.json()["status"] == "created"
    r = client.post("/catalog/internal/index", json=payload, headers=auth(role="admin"))
    assert r.json()["status"] == "updated"
