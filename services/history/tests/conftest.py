import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"] = "test-secret-for-unit-tests-32chars!"
os.environ["AUTH_SESSION_CHECK"] = "off"
os.environ.pop("RABBITMQ_URL", None)

import pytest
from fastapi.testclient import TestClient

from fincommon.clients import ServiceUnavailable
from fincommon.events import EventPublisher
from fincommon.security import create_access_token
from app.db import Base, engine
from app.main import app, get_catalog, get_publisher


def auth(user_id=1):
    return {"Authorization": f"Bearer {create_access_token(user_id, f'u{user_id}', 'user', 'sid')}"}


class FakeCatalog:
    down = False

    def get_tracks(self, ids):
        if self.down:
            raise ServiceUnavailable("x")
        return {i: {"id": i, "title": f"Pesma {i}"} for i in ids}


class FlakyPublisher(EventPublisher):
    def __init__(self):
        super().__init__(url="")
        self.fail = False

    def publish(self, routing_key, payload, event=None):
        if self.fail:
            raise RuntimeError("broker down")
        return super().publish(routing_key, payload, event)


@pytest.fixture()
def publisher():
    return FlakyPublisher()


@pytest.fixture()
def catalog():
    return FakeCatalog()


@pytest.fixture()
def client(publisher, catalog):
    Base.metadata.drop_all(engine)
    app.dependency_overrides[get_publisher] = lambda: publisher
    app.dependency_overrides[get_catalog] = lambda: catalog
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
