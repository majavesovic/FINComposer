import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"] = "test-secret-for-unit-tests-32chars!"
os.environ["AUTH_SESSION_CHECK"] = "off"
os.environ["INTERNAL_TOKEN"] = "test-internal"

import pytest
from fastapi.testclient import TestClient

from fincommon.clients import ServiceUnavailable
from fincommon.security import create_access_token
from app.db import Base, engine
from app.main import app, get_catalog


def auth(user_id=1, username="marko", role="user"):
    return {"Authorization": f"Bearer {create_access_token(user_id, username, role, 'sid')}"}


class FakeCatalog:
    def __init__(self):
        self.tracks = {i: {"id": i, "title": f"Pesma {i}", "artist": "Izvođač", "available": True}
                       for i in range(1, 21)}
        self.down = False

    def get_tracks(self, ids):
        if self.down:
            raise ServiceUnavailable("down")
        return {i: self.tracks[i] for i in ids if i in self.tracks}


@pytest.fixture()
def catalog():
    return FakeCatalog()


@pytest.fixture()
def client(catalog):
    Base.metadata.drop_all(engine)
    app.dependency_overrides[get_catalog] = lambda: catalog
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
