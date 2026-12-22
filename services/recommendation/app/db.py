import os

from sqlalchemy.orm import DeclarativeBase, sessionmaker

from fincommon.db import make_engine

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./recommendation.db")
engine = make_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
