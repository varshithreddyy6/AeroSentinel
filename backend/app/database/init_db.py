"""Database initialization: ORM tables, FTS5 full-text index, triggers, indexes.

The FTS5 virtual table indexes frame captions, object descriptions and
location text so that frames can be searched by natural-language description
in addition to structured columns.

A demo user is also seeded on first run so the application is usable
immediately after a fresh install (credentials documented in the README).
"""
from __future__ import annotations

from sqlalchemy import text

from app.core.security import hash_password
from app.database.db import Base, engine
from app.database.models import (  # noqa: F401  (register models on Base)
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

# Demo account seeded on first run (documented in README).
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

# Keep the FTS index in sync with the frames table.
_TRIGGERS = [
    (
        f"trigger_frames_ai",
        f"""
        CREATE TRIGGER IF NOT EXISTS {FTS_TABLE}_ai AFTER INSERT ON frames BEGIN
            INSERT INTO {FTS_TABLE}(frame_id, caption, object_descriptions, location, timestamp_text)
            VALUES (new.id, new.caption, '', new.location, datetime(new.timestamp, 'unixepoch'));
        END;
        """,
    ),
    (
        f"trigger_frames_ad",
        f"""
        CREATE TRIGGER IF NOT EXISTS {FTS_TABLE}_ad AFTER DELETE ON frames BEGIN
            INSERT INTO {FTS_TABLE}({FTS_TABLE}) VALUES ('delete', old.id, new.caption, '', old.location, datetime(old.timestamp, 'unixepoch'));
        END;
        """,
    ),
    (
        f"trigger_frames_au",
        f"""
        CREATE TRIGGER IF NOT EXISTS {FTS_TABLE}_au AFTER UPDATE ON frames BEGIN
            INSERT INTO {FTS_TABLE}({FTS_TABLE}) VALUES ('delete', old.id, old.caption, '', old.location, datetime(old.timestamp, 'unixepoch'));
            INSERT INTO {FTS_TABLE}(frame_id, caption, object_descriptions, location, timestamp_text)
            VALUES (new.id, new.caption, '', new.location, datetime(new.timestamp, 'unixepoch'));
        END;
        """,
    ),
]

# The object_descriptions column of the FTS table is refreshed by a trigger
# on detected_objects so that searching "blue truck" finds frames whose
# detected objects match.
_OBJ_TRIGGERS = [
    (
        f"trigger_obj_ai",
        f"""
        CREATE TRIGGER IF NOT EXISTS {FTS_TABLE}_obj_ai AFTER INSERT ON detected_objects BEGIN
            UPDATE {FTS_TABLE}
               SET object_descriptions = (
                   SELECT group_concat(description, ' ')
                     FROM detected_objects d
                    WHERE d.frame_id = new.frame_id
               )
             WHERE frame_id = new.frame_id;
        END;
        """,
    ),
    (
        f"trigger_obj_ad",
        f"""
        CREATE TRIGGER IF NOT EXISTS {FTS_TABLE}_obj_ad AFTER DELETE ON detected_objects BEGIN
            UPDATE {FTS_TABLE}
               SET object_descriptions = (
                   SELECT group_concat(description, ' ')
                     FROM detected_objects d
                    WHERE d.frame_id = old.frame_id
               )
             WHERE frame_id = old.frame_id;
        END;
        """,
    ),
    (
        f"trigger_obj_au",
        f"""
        CREATE TRIGGER IF NOT EXISTS {FTS_TABLE}_obj_au AFTER UPDATE ON detected_objects BEGIN
            UPDATE {FTS_TABLE}
               SET object_descriptions = (
                   SELECT group_concat(description, ' ')
                     FROM detected_objects d
                    WHERE d.frame_id = new.frame_id
               )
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
    """Create the demo account if it does not yet exist (first-run seed)."""
    from app.database.db import SessionLocal

    with SessionLocal() as db:
        existing = db.query(User).filter(User.email == DEMO_EMAIL).first()
        if existing:
            return
        password_hash, salt = hash_password(DEMO_PASSWORD)
        db.add(User(email=DEMO_EMAIL, password_hash=password_hash, salt=salt))
        db.commit()


def init_db() -> None:
    """Create all tables, the FTS5 index, triggers and secondary indexes,
    then seed the demo user on first run."""
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(text(_FTS_DDL))
        for name, ddl in _TRIGGERS + _OBJ_TRIGGERS:
            conn.execute(text(ddl))
        for ddl in _EXTRA_INDEXES:
            conn.execute(text(ddl))
    _seed_demo_user()


def fts_available() -> bool:
    """Return True when SQLite was compiled with FTS5 support."""
    try:
        with engine.connect() as conn:
            conn.execute(text(f"SELECT count(*) FROM pragma_table_info('{FTS_TABLE}')"))
        return True
    except Exception:
        return False
