from fincommon.clients import CatalogClient
from fincommon.events import EventPublisher

from app.db import SessionLocal
from app.main import flush_outbox, get_catalog, get_publisher, is_full_listen, state

from .conftest import auth


def send(client, track_id, event_type, position=0, duration=None, user=1):
    r = client.post("/history/events", json={"track_id": track_id, "event_type": event_type,
                                             "position_sec": position, "duration_sec": duration},
                    headers=auth(user))
    assert r.status_code == 202, r.text
    return r.json()


def test_full_listen_rule():
    assert is_full_listen("completed", 180, 200)
    assert not is_full_listen("completed", 100, 200)
    assert is_full_listen("completed", 240, 3600)  # dugacak zapis: 4 minuta je dovoljno
    assert not is_full_listen("started", 200, 200)
    assert is_full_listen("completed", 31, None)
    assert not is_full_listen("completed", 10, None)


def test_defaults():
    state.clear()
    assert isinstance(get_publisher(), EventPublisher) and isinstance(get_catalog(), CatalogClient)
    state.clear()


def test_requires_auth(client):
    assert client.get("/health").status_code == 200
    assert client.post("/history/events", json={"track_id": 1, "event_type": "started"}).status_code == 401
    assert client.get("/history").status_code == 401


def test_validation(client):
    assert client.post("/history/events", json={"track_id": 1, "event_type": "liked"},
                       headers=auth()).status_code == 422
    assert client.post("/history/events", json={"track_id": 0, "event_type": "started"},
                       headers=auth()).status_code == 422


def test_events_published_and_classified(client, publisher):
    assert send(client, 5, "started")["counts_as_listen"] is False
    done = send(client, 5, "completed", 190, 200)
    assert done["counts_as_listen"] is True and done["published"] is True
    short = send(client, 6, "completed", 20, 200)
    assert short["counts_as_listen"] is False
    send(client, 7, "skipped", 12, 200)
    keys = [e["routing_key"] for e in publisher.sent]
    assert keys == ["listening.started", "listening.completed", "listening.completed", "listening.skipped"]
    assert publisher.sent[1]["payload"] == {"user_id": 1, "track_id": 5, "event_type": "completed",
                                            "play_id": None, "position_sec": 190.0, "duration_sec": 200.0,
                                            "counts_as_listen": True}


def test_history_and_stats(client, catalog):
    send(client, 1, "started")
    send(client, 1, "completed", 200, 200)
    send(client, 2, "skipped", 5, 100)
    send(client, 3, "started", user=2)
    h = client.get("/history", headers=auth()).json()
    assert h["total"] == 3 and h["items"][0]["track"]["title"] == "Pesma 2"
    only = client.get("/history?only_listens=true", headers=auth()).json()
    assert only["total"] == 1 and only["items"][0]["track_id"] == 1
    page = client.get("/history?page=2&page_size=2", headers=auth()).json()
    assert len(page["items"]) == 1 and page["pages"] == 2
    stats = client.get("/history/stats", headers=auth()).json()
    assert stats == {"started": 1, "completed_listens": 1, "skipped": 1, "unique_tracks": 2, "pending_outbox": 0}
    catalog.down = True
    assert client.get("/history", headers=auth()).json()["items"][0]["track"] is None


def test_outbox_retries_unpublished(client, publisher):
    publisher.fail = True
    r = send(client, 9, "completed", 100, 100)
    assert r["published"] is False
    assert client.get("/history/stats", headers=auth()).json()["pending_outbox"] == 1
    with SessionLocal() as db:
        assert flush_outbox(db, publisher) == 0
    publisher.fail = False
    with SessionLocal() as db:
        assert flush_outbox(db, publisher) == 1
    assert client.get("/history/stats", headers=auth()).json()["pending_outbox"] == 0
    assert publisher.sent[-1]["routing_key"] == "listening.completed"
