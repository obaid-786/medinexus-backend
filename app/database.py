"""SQLAlchemy engine, session factory and table bootstrap."""
import logging
import time

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import settings

logger = logging.getLogger("medicare.db")

engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def get_db():
    """FastAPI dependency that yields a scoped session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db(retries: int = 15, delay: int = 2) -> None:
    """Create tables, retrying while Postgres boots inside docker-compose."""
    from . import models  # noqa: F401  (ensures models are registered)

    for attempt in range(1, retries + 1):
        try:
            Base.metadata.create_all(bind=engine)
            logger.info("Database ready (attempt %s).", attempt)
            return
        except Exception as exc:  # pragma: no cover - infra retry
            logger.warning("DB not ready (%s/%s): %s", attempt, retries, exc)
            time.sleep(delay)
    raise RuntimeError("Could not connect to the database.")