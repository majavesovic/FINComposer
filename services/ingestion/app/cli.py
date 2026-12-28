"""Pokretanje ingestion posla iz komandne linije:

    python -m app.cli --source demo --limit 500
    python -m app.cli --source internet_archive --limit 10000
"""
import argparse
import logging

from .db import Base, SessionLocal, engine
from .main import create_job
from .pipeline import Pipeline, make_sink
from .sources.registry import SOURCES


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="FINComposer ingestion")
    parser.add_argument("--source", choices=sorted(SOURCES), default="demo")
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        job = create_job(db, args.source, args.limit, "cli")
    job = Pipeline(SessionLocal, make_sink()).run(job.id)
    print(f"Posao {job.id}: {job.status} - {job.message}")
    return 0 if job.status == "completed" else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
