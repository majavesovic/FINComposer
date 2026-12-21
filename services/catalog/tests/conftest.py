import os
import tempfile

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"] = "test-secret-for-unit-tests-32chars!"
os.environ["AUTH_SESSION_CHECK"] = "off"
os.environ["INTERNAL_TOKEN"] = "test-internal"
os.environ.pop("RABBITMQ_URL", None)
STORAGE = tempfile.mkdtemp(prefix="fin-audio-")
os.environ["STORAGE_DIR"] = STORAGE

import pytest
from fastapi.testclient import TestClient

from fincommon.security import create_access_token
from app.db import Base, SessionLocal, engine
from app.indexer import upsert_track
from app.main import app
from app.schemas import IngestedTrack


def token_for(user_id=1, username="marko", role="user"):
    return create_access_token(user_id, username, role, "sid-test")


def auth(user_id=1, role="user"):
    return {"Authorization": f"Bearer {token_for(user_id, role=role)}"}


INTERNAL = {"X-Internal-Token": "test-internal"}

SAMPLE = [
    ("Sunce i more", ["Ana Ras"], "Leto", "Pop", 2019),
    ("Noćna vožnja", ["Djordje Beat"], "Grad", "Electronic", 2021),
    ("Plavi blues", ["Mika Blues Band"], "Kisa", "Blues", 2010),
    ("Ritam srca", ["Ana Ras", "Djordje Beat"], "Leto", "Pop", 2020),
    ("Tiha jutra", ["Klavir Kvartet"], "Jutro", "Classical", 2005),
]


def add_track(db, i, title, artists, album, genre, year, write_file=True):
    rel = f"test/{i}.wav"
    if write_file:
        os.makedirs(os.path.join(STORAGE, "test"), exist_ok=True)
        with open(os.path.join(STORAGE, rel), "wb") as f:
            f.write(b"RIFF" + bytes(range(256)) * 8)
    status, t = upsert_track(db, IngestedTrack(source="test", source_id=str(i), title=title, artists=artists,
                                               album=album, genre=genre, duration=180.0 + i, year=year,
                                               file_path=rel, file_size=2052, checksum=f"sum{i}"))
    return t


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        with SessionLocal() as db:
            for i, row in enumerate(SAMPLE, start=1):
                add_track(db, i, *row)
        yield c
    Base.metadata.drop_all(engine)
