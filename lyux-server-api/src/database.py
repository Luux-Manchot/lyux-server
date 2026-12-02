"""SQLAlchemy database foundation for the LyuX API."""

import os
from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


CONTAINER_DATA_DIR = Path("/app/data")
LOCAL_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR = Path(
    os.getenv(
        "LYUX_DATA_DIR",
        str(CONTAINER_DATA_DIR if CONTAINER_DATA_DIR.exists() else LOCAL_DATA_DIR),
    )
)
DATABASE_PATH = DATA_DIR / "lyux.db"
DATABASE_URL = f"sqlite:///{DATABASE_PATH.as_posix()}"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False, "timeout": 30},
    echo=False,
)


@event.listens_for(engine, "connect")
def _configure_sqlite_connection(connection, _record) -> None:
    cursor = connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
    finally:
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Base class for SQLAlchemy ORM models."""


def configure_database() -> None:
    """Create the data directory and enable WAL without creating tables."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA journal_mode=WAL")


def get_db() -> Generator[Session, None, None]:
    """Yield a request-scoped session and always release its connection."""
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()