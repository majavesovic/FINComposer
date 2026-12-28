import os
import tempfile

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"] = "test-secret-for-unit-tests-32chars!"
os.environ["AUTH_SESSION_CHECK"] = "off"
os.environ["INGEST_SYNC"] = "1"
os.environ["INGEST_REQUEST_INTERVAL"] = "0"
os.environ.pop("RABBITMQ_URL", None)
os.environ.pop("AUTO_SEED_DEMO", None)
os.environ["STORAGE_DIR"] = tempfile.mkdtemp(prefix="fin-ingest-")

import pytest
from fastapi.testclient import TestClient

from fincommon.security import create_access_token
from app import main as main_module
from app.db import Base, SessionLocal, engine
from app.pipeline import EventSink, Pipeline


def auth(role="admin", user_id=1):
    return {"Authorization": f"Bearer {create_access_token(user_id, 'admin', role, 'sid')}"}


@pytest.fixture()
def db_reset():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture()
def client(db_reset):
    sink = EventSink()
    main_module.state["pipeline"] = Pipeline(SessionLocal, sink)
    with TestClient(main_module.app) as c:
        c.sink = sink
        yield c
    main_module.state.clear()
