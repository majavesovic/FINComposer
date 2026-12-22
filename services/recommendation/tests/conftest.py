import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"] = "test-secret-for-unit-tests-32chars!"
os.environ["AUTH_SESSION_CHECK"] = "off"
os.environ.pop("RABBITMQ_URL", None)

import pytest
from fastapi.testclient import TestClient

from fincommon.clients import ServiceUnavailable
from fincommon.security import create_access_token
from app.clients import get_catalog, get_playlists
from app.db import Base, SessionLocal, engine
from app.main import app

GENRES = ["Pop", "Rock", "Jazz", "Blues", "Metal", "Classical", "Dance", "Ambient"]


def auth(user_id=1):
    return {"Authorization": f"Bearer {create_access_token(user_id, f'u{user_id}', 'user', 'sid')}"}


def make_track(i):
    genre = GENRES[i % len(GENRES)]
    artist = f"Artist {i % 10}"
    return {"id": i, "title": f"Pesma {i}", "artists": [artist], "artist": artist, "genre": genre,
            "available": True}


class FakeCatalog:
    def __init__(self, n=80):
        self.tracks = {i: make_track(i) for i in range(1, n + 1)}
        self.down = False

    def get_tracks(self, ids):
        if self.down:
            raise ServiceUnavailable("down")
        return {i: self.tracks[i] for i in ids if i in self.tracks}

    def candidates(self, genres=None, artists=None, exclude=None, limit=100):
        if self.down:
            raise ServiceUnavailable("down")
        gl = {g.lower() for g in genres or []}
        al = {a.lower() for a in artists or []}
        ex = set(exclude or [])
        out = [t for t in self.tracks.values() if t["id"] not in ex and t["available"] and
               ((not gl and not al) or t["genre"].lower() in gl or t["artist"].lower() in al)]
        return out[:limit]


class FakePlaylists:
    def __init__(self):
        self.data = {"own": [], "public": []}
        self.down = False

    def similarity_data(self, user_id):
        if self.down:
            raise ServiceUnavailable("down")
        return self.data


@pytest.fixture()
def catalog():
    return FakeCatalog()


@pytest.fixture()
def playlists():
    return FakePlaylists()


@pytest.fixture()
def db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        yield s
    Base.metadata.drop_all(engine)


@pytest.fixture()
def client(catalog, playlists, db):
    app.dependency_overrides[get_catalog] = lambda: catalog
    app.dependency_overrides[get_playlists] = lambda: playlists
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
