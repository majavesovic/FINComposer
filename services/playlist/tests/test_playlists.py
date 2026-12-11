from fincommon.clients import CatalogClient

from app.main import get_catalog

from .conftest import auth

ANA = auth(2, "ana")
ADMIN = auth(99, "admin", "admin")


def create(client, name="Moja lista", headers=None, public=False):
    r = client.post("/playlists", json={"name": name, "is_public": public}, headers=headers or auth())
    assert r.status_code == 201, r.text
    return r.json()


def test_health_and_auth_required(client):
    assert client.get("/health").status_code == 200
    assert client.get("/playlists").status_code == 401
    assert isinstance(get_catalog(), CatalogClient)


def test_crud(client):
    p = create(client)
    assert p["track_count"] == 0 and p["owner_username"] == "marko" and p["is_public"] is False
    assert [x["id"] for x in client.get("/playlists", headers=auth()).json()] == [p["id"]]
    r = client.put(f"/playlists/{p['id']}", json={"name": "Novo ime", "description": "opis", "is_public": True},
                   headers=auth())
    assert r.json()["name"] == "Novo ime" and r.json()["is_public"] is True
    assert client.get(f"/playlists/{p['id']}", headers=auth()).json()["description"] == "opis"
    assert client.delete(f"/playlists/{p['id']}", headers=auth()).status_code == 204
    assert client.get(f"/playlists/{p['id']}", headers=auth()).status_code == 404


def test_validation(client):
    assert client.post("/playlists", json={"name": ""}, headers=auth()).status_code == 422
    assert client.post("/playlists", json={"name": "x" * 101}, headers=auth()).status_code == 422


def test_add_remove_reorder(client):
    p = create(client)
    pid = p["id"]
    for t in (5, 3, 9):
        assert client.post(f"/playlists/{pid}/tracks", json={"track_id": t}, headers=auth()).status_code == 201
    d = client.get(f"/playlists/{pid}", headers=auth()).json()
    assert [i["track_id"] for i in d["items"]] == [5, 3, 9]
    assert d["items"][0]["track"]["title"] == "Pesma 5" and d["is_owner"] is True
    r = client.put(f"/playlists/{pid}/tracks/order", json={"track_ids": [9, 5, 3]}, headers=auth())
    assert r.status_code == 200
    d = client.get(f"/playlists/{pid}", headers=auth()).json()
    assert [i["track_id"] for i in d["items"]] == [9, 5, 3] and [i["position"] for i in d["items"]] == [0, 1, 2]
    assert client.delete(f"/playlists/{pid}/tracks/5", headers=auth()).status_code == 204
    d = client.get(f"/playlists/{pid}", headers=auth()).json()
    assert [(i["track_id"], i["position"]) for i in d["items"]] == [(9, 0), (3, 1)]
    assert client.delete(f"/playlists/{pid}/tracks/5", headers=auth()).status_code == 404


def test_duplicate_and_missing_track(client):
    pid = create(client)["id"]
    client.post(f"/playlists/{pid}/tracks", json={"track_id": 1}, headers=auth())
    r = client.post(f"/playlists/{pid}/tracks", json={"track_id": 1}, headers=auth())
    assert r.status_code == 409
    r = client.post(f"/playlists/{pid}/tracks", json={"track_id": 999}, headers=auth())
    assert r.status_code == 404
    assert client.post(f"/playlists/{pid}/tracks", json={"track_id": 0}, headers=auth()).status_code == 422


def test_invalid_reorder(client):
    pid = create(client)["id"]
    client.post(f"/playlists/{pid}/tracks", json={"track_id": 1}, headers=auth())
    client.post(f"/playlists/{pid}/tracks", json={"track_id": 2}, headers=auth())
    for bad in ([1], [1, 2, 3], [1, 1], [2, 3]):
        assert client.put(f"/playlists/{pid}/tracks/order", json={"track_ids": bad},
                          headers=auth()).status_code == 422


def test_batch_add(client):
    pid = create(client)["id"]
    client.post(f"/playlists/{pid}/tracks", json={"track_id": 1}, headers=auth())
    r = client.post(f"/playlists/{pid}/tracks/batch", json={"track_ids": [1, 2, 2, 3, 500]}, headers=auth()).json()
    assert r == {"added": [2, 3], "duplicates": [1], "missing": [500], "track_count": 3}


def test_private_playlist_access(client):
    pid = create(client)["id"]
    assert client.get(f"/playlists/{pid}", headers=ANA).status_code == 403
    assert client.get(f"/playlists/{pid}/play", headers=ANA).status_code == 403
    assert client.put(f"/playlists/{pid}", json={"name": "hak"}, headers=ANA).status_code == 403
    assert client.delete(f"/playlists/{pid}", headers=ANA).status_code == 403
    assert client.post(f"/playlists/{pid}/tracks", json={"track_id": 1}, headers=ANA).status_code == 403
    assert client.get("/playlists", headers=ANA).json() == []
    # administrator ima pristup
    assert client.get(f"/playlists/{pid}", headers=ADMIN).status_code == 200


def test_public_playlist_read_only_for_others(client):
    pid = create(client, "Javna", public=True)["id"]
    create(client, "Privatna")
    d = client.get(f"/playlists/{pid}", headers=ANA)
    assert d.status_code == 200 and d.json()["is_owner"] is False
    assert client.put(f"/playlists/{pid}", json={"name": "x"}, headers=ANA).status_code == 403
    names = [p["name"] for p in client.get("/playlists/public", headers=ANA).json()]
    assert names == ["Javna"]
    assert client.get("/playlists/public?q=jav", headers=ANA).json()[0]["name"] == "Javna"
    assert client.get("/playlists/public?q=nema", headers=ANA).json() == []


def test_play(client, catalog):
    pid = create(client)["id"]
    r = client.get(f"/playlists/{pid}/play", headers=auth()).json()
    assert r["tracks"] == [] and r["message"] == "Plejlista je prazna"
    for t in (4, 2, 7):
        client.post(f"/playlists/{pid}/tracks", json={"track_id": t}, headers=auth())
    catalog.tracks[2]["available"] = False
    del catalog.tracks[7]
    r = client.get(f"/playlists/{pid}/play", headers=auth()).json()
    assert [t["id"] for t in r["tracks"]] == [4] and r["skipped"] == [2, 7] and "preskočeno" in r["message"]
    d = client.get(f"/playlists/{pid}", headers=auth()).json()
    assert [i["available"] for i in d["items"]] == [True, False, False]
    catalog.tracks[2]["available"] = True
    r = client.get(f"/playlists/{pid}/play", headers=auth()).json()
    assert [t["id"] for t in r["tracks"]] == [4, 2]


def test_catalog_down(client, catalog):
    pid = create(client)["id"]
    catalog.down = True
    r = client.post(f"/playlists/{pid}/tracks", json={"track_id": 1}, headers=auth())
    assert r.status_code == 503


def test_internal_similarity_data(client):
    mine = create(client, "Moja")["id"]
    client.post(f"/playlists/{mine}/tracks", json={"track_id": 1}, headers=auth())
    pub = create(client, "Anina javna", headers=ANA, public=True)["id"]
    client.post(f"/playlists/{pub}/tracks", json={"track_id": 1}, headers=ANA)
    client.post(f"/playlists/{pub}/tracks", json={"track_id": 2}, headers=ANA)
    create(client, "Anina privatna", headers=ANA)
    assert client.get("/playlists/internal/similarity-data?user_id=1").status_code == 403
    r = client.get("/playlists/internal/similarity-data?user_id=1",
                   headers={"X-Internal-Token": "test-internal"}).json()
    assert r["own"] == [{"id": mine, "name": "Moja", "owner_id": 1, "track_ids": [1]}]
    assert [p["name"] for p in r["public"]] == ["Anina javna"] and r["public"][0]["track_ids"] == [1, 2]
