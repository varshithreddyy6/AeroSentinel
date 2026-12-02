
"""Database engine and session management (SQLite + SQLAlchemy)."""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker

from app.core.config import settings


# Parse the configured URL so SQLite paths can be prepared before connecting.
database_url = make_url(settings.database_url)
is_sqlite = database_url.get_backend_name() == "sqlite"

# Create the parent directory for file-based SQLite databases.
# This prevents startup failures when the configured directory does not exist.
if is_sqlite:
    sqlite_path = database_url.database

    if sqlite_path and sqlite_path != ":memory:":
        db_path = Path(sqlite_path).expanduser()

        if not db_path.is_absolute():
            db_path = (Path.cwd() / db_path).resolve()

        db_path.parent.mkdir(parents=True, exist_ok=True)


engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if is_sqlite else {},
    pool_pre_ping=True,
)

# Enable foreign keys and write-ahead logging for SQLite connections.
if is_sqlite:

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):  # noqa: ANN001
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def get_db():
    """FastAPI dependency that yields a scoped database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
