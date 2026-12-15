import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"] = "test-secret-for-unit-tests-32chars!"
os.environ["ADMIN_PASSWORD"] = "adminpass123"
os.environ["ADMIN_USERNAME"] = "admin"
os.environ["BCRYPT_ROUNDS"] = "4"

import pytest
from fastapi.testclient import TestClient

from app.db import Base, engine
from app.main import app


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(engine)


def register(client, username="marko", password="lozinka123", email=None):
    r = client.post("/auth/register", json={"username": username, "password": password,
                                            "email": email or f"{username}@test.rs"})
    assert r.status_code == 201, r.text
    return r.json()


def login(client, username="marko", password="lozinka123"):
    r = client.post("/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}
