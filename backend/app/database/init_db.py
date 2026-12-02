
"""Database initialization: ORM tables, FTS5 full-text index, triggers and indexes.

The FTS index supports searching frame captions, object descriptions,
locations and timestamps.

A demo user is seeded on first run so the application is usable
immediately after a fresh installation.
"""
from __future__ import annotations

from sqlalchemy import text

from app.core.security import hash_password
from app.database.db import Base, engine
from app.database.models import (  # noqa: F401
    Alert,
    AgentConversation,
    AgentMessage,
    DetectedObject,
    Event,
    Frame,
    MonitoringSession,
    Telemetry,
    User,
    Video,
)


FTS_TABLE = "frames_fts"

# Demo account seeded on first run.
DEMO_EMAIL = "demo@flytbase.dev"
DEMO_PASSWORD = "password123"


_FTS_DDL = f"""
CREATE VIRTUAL TABLE IF NOT EXISTS {FTS_TABLE} USING fts5(
    frame_id UNINDEXED,
    caption,
    object_descriptions,
    location,
    timestamp_text,
    tokenize = 'porter unicode61'
);
"""


# Frame triggers keep the full-text index synchronized with the frames table.
# Timestamps are converted to text because Frame.timestamp is a DateTime field,
# not a Unix timestamp.
_TRIGGERS = [
    (
        f"{FTS_TABLE}_ai",
        f"""
        CREATE TRIGGER IF NOT EXISTS {FTS_TABLE}_ai
        AFTER INSERT ON frames
        BEGIN
            INSERT INTO {FTS_TABLE}(
                frame_id,
                caption,
                object_descriptions,
                location,
                timestamp_text
            )
            VALUES (
                new.id,
                COALESCE(new.caption, ''),
                COALESCE((
                    SELECT group_concat(description, ' ')
                    FROM detected_objects
                    WHERE frame_id = new.id
                ), ''),
                COALESCE(new.location, ''),
                COALESCE(CAST(new.timestamp AS TEXT), '')
            );
        END;
        """,
    ),
    (
        f"{FTS_TABLE}_ad",
        f"""
        CREATE TRIGGER IF NOT EXISTS {FTS_TABLE}_ad
        AFTER DELETE ON frames
        BEGIN
            DELETE FROM {FTS_TABLE}
            WHERE frame_id = old.id;
        END;
        """,
    ),
    (
        f"{FTS_TABLE}_au",
        f"""
        CREATE TRIGGER IF NOT EXISTS {FTS_TABLE}_au
        AFTER UPDATE ON frames
        BEGIN
            DELETE FROM {FTS_TABLE}
            WHERE frame_id = old.id;

            INSERT INTO {FTS_TABLE}(
                frame_id,
                caption,
                object_descriptions,
                location,
                timestamp_text
            )
            VALUES (
                new.id,
                COALESCE(new.caption, ''),
                COALESCE((
                    SELECT group_concat(description, ' ')
                    FROM detected_objects
                    WHERE frame_id = new.id
                ), ''),
                COALESCE(new.location, ''),
                COALESCE(CAST(new.timestamp AS TEXT), '')
            );
        END;
        """,
    ),
]


# Object triggers keep frame object descriptions synchronized.
_OBJ_TRIGGERS = [
    (
        f"{FTS_TABLE}_obj_ai",
        f"""
        CREATE TRIGGER IF NOT EXISTS {FTS_TABLE}_obj_ai
        AFTER INSERT ON detected_objects
        BEGIN
            UPDATE {FTS_TABLE}
            SET object_descriptions = COALESCE((
                SELECT group_concat(description, ' ')
                FROM detected_objects
                WHERE frame_id = new.frame_id
            ), '')
            WHERE frame_id = new.frame_id;
        END;
        """,
    ),
    (
        f"{FTS_TABLE}_obj_ad",
        f"""
        CREATE TRIGGER IF NOT EXISTS {FTS_TABLE}_obj_ad
        AFTER DELETE ON detected_objects
        BEGIN
            UPDATE {FTS_TABLE}
            SET object_descriptions = COALESCE((
                SELECT group_concat(description, ' ')
                FROM detected_objects
                WHERE frame_id = old.frame_id
            ), '')
            WHERE frame_id = old.frame_id;
        END;
        """,
    ),
    (
        f"{FTS_TABLE}_obj_au",
        f"""
        CREATE TRIGGER IF NOT EXISTS {FTS_TABLE}_obj_au
        AFTER UPDATE ON detected_objects
        BEGIN
            UPDATE {FTS_TABLE}
            SET object_descriptions = COALESCE((
                SELECT group_concat(description, ' ')
                FROM detected_objects
                WHERE frame_id = old.frame_id
            ), '')
            WHERE frame_id = old.frame_id;

            UPDATE {FTS_TABLE}
            SET object_descriptions = COALESCE((
                SELECT group_concat(description, ' ')
                FROM detected_objects
                WHERE frame_id = new.frame_id
            ), '')
            WHERE frame_id = new.frame_id;
        END;
        """,
    ),
]


_EXTRA_INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_frames_session_ts ON frames(session_id, timestamp)",
    "CREATE INDEX IF NOT EXISTS idx_frames_location ON frames(location)",
    "CREATE INDEX IF NOT EXISTS idx_objects_category_desc ON detected_objects(category, description)",
    "CREATE INDEX IF NOT EXISTS idx_events_category ON events(category)",
    "CREATE INDEX IF NOT EXISTS idx_alerts_severity ON alerts(severity)",
    "CREATE INDEX IF NOT EXISTS idx_telemetry_session_ts ON telemetry(session_id, timestamp)",
]


def _seed_demo_user() -> None:
    """Create the demo account if it does not already exist."""
    from app.database.db import SessionLocal

    with SessionLocal() as db:
        existing = db.query(User).filter(User.email == DEMO_EMAIL).first()

        if existing:
            return

        password_hash, salt = hash_password(DEMO_PASSWORD)

        db.add(
            User(
                email=DEMO_EMAIL,
                password_hash=password_hash,
                salt=salt,
            )
        )
        db.commit()


def init_db() -> None:
    """Create tables, rebuild the FTS index, install triggers and seed the demo user."""

    # Create all SQLAlchemy ORM tables first.
    Base.metadata.create_all(bind=engine)

    with engine.begin() as conn:

        # Create the FTS5 virtual table if it does not already exist.
        conn.execute(text(_FTS_DDL))

        # Recreate triggers so corrected definitions replace older versions.
        for trigger_name, ddl in _TRIGGERS + _OBJ_TRIGGERS:
            conn.execute(text(f"DROP TRIGGER IF EXISTS {trigger_name}"))
            conn.execute(text(ddl))

        # Create additional database indexes.
        for ddl in _EXTRA_INDEXES:
            conn.execute(text(ddl))

        # Rebuild the FTS index from the existing database records.
        # This also repairs any stale index created by the previous triggers.
        conn.execute(text(f"DELETE FROM {FTS_TABLE}"))

        conn.execute(
            text(
                f"""
                INSERT INTO {FTS_TABLE}(
                    frame_id,
                    caption,
                    object_descriptions,
                    location,
                    timestamp_text
                )
                SELECT
                    f.id,
                    COALESCE(f.caption, ''),
                    COALESCE((
                        SELECT group_concat(d.description, ' ')
                        FROM detected_objects AS d
                        WHERE d.frame_id = f.id
                    ), ''),
                    COALESCE(f.location, ''),
                    COALESCE(CAST(f.timestamp AS TEXT), '')
                FROM frames AS f;
                """
            )
        )

    # Seed the demo account after the database tables are ready.
    _seed_demo_user()


def fts_available() -> bool:
    """Return True when the FTS5 index is available."""
    try:
        with engine.connect() as conn:
            conn.execute(text(f"SELECT count(*) FROM {FTS_TABLE}"))
        return True
    except Exception:
        return False
