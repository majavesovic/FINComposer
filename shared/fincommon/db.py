"""Pomocne funkcije za SQLAlchemy konekciju (PostgreSQL u produkciji, SQLite u testovima)."""
import logging
import time

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool

log = logging.getLogger("fincommon.db")


def make_engine(url: str) -> Engine:
    kwargs = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if url in ("sqlite://", "sqlite:///:memory:"):
            kwargs["poolclass"] = StaticPool
    else:
        kwargs["pool_pre_ping"] = True
        kwargs["pool_size"] = 10
        kwargs["max_overflow"] = 20
    return create_engine(url, **kwargs)


def wait_for_db(engine: Engine, retries: int = 30, delay: float = 2.0) -> None:
    """Ceka da baza postane dostupna (kontejneri se ne pokrecu istovremeno)."""
    for attempt in range(1, retries + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return
        except Exception as exc:  # pragma: no cover - zavisi od okruzenja
            log.warning("Baza nije dostupna (%s/%s): %s", attempt, retries, exc)
            time.sleep(delay)
    raise RuntimeError("Baza podataka nije dostupna")  # pragma: no cover
