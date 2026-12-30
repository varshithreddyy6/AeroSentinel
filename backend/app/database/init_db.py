"""Database initialization: ORM tables, FTS5 full-text index, triggers, indexes.

The FTS5 virtual table indexes frame captions, object descriptions and
location text so that frames can be searched by natural-language description
in addition to structured columns. User accounts are created through the
registration flow; initialization does not install a predictable login.
"""
from __future__ import annotations

from sqlalchemy import text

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

# Keep the old local demo-account identifier only for legacy ownership migration.
# It is not created on fresh installs and has no associated default password.
LEGACY_DEMO_EMAIL = "demo@aerosentinel.dev"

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
            DELETE FROM {FTS_TABLE} WHERE frame_id = old.id;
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
    "CREATE INDEX IF NOT EXISTS idx_alerts_location ON alerts(location)",
    "CREATE INDEX IF NOT EXISTS idx_telemetry_session_ts ON telemetry(session_id, timestamp)",
]



def _migrate_user_id_column() -> None:
    """Add the ``user_id`` column to existing ``monitoring_sessions`` tables.

    The project has no alembic; ``create_all`` does not alter existing tables.
    For databases created before the C1 fix, add the column (nullable) and
    associate existing rows with the legacy local demo account when present.
    """
    with engine.begin() as conn:
        cols = {
            row[1]
            for row in conn.execute(
                text("PRAGMA table_info(monitoring_sessions)")
            ).all()
        }
        if "user_id" in cols:
            return
        conn.execute(
            text(
                "ALTER TABLE monitoring_sessions "
                "ADD COLUMN user_id VARCHAR(36)"
            )
        )
        # Preserve ownership for databases that already have the legacy account.
        from app.database.db import SessionLocal

        with SessionLocal() as db:
            demo = db.query(User).filter(User.email == LEGACY_DEMO_EMAIL).first()
            if demo is not None:
                db.execute(
                    text(
                        "UPDATE monitoring_sessions SET user_id = :uid "
                        "WHERE user_id IS NULL"
                    ),
                    {"uid": demo.id},
                )
                db.commit()


def _migrate_alert_location_column() -> None:
    """Add the ``location`` column to an existing ``alerts`` table.

    SQLAlchemy ``create_all`` creates new tables but does not alter existing
    ones. Keep existing SQLite deployments compatible with the Alert.location
    field used by cooldown suppression and the alerts API.
    """
    with engine.begin() as conn:
        cols = {
            row[1]
            for row in conn.execute(text("PRAGMA table_info(alerts)")).all()
        }
        if "location" not in cols:
            conn.execute(
                text(
                    "ALTER TABLE alerts ADD COLUMN location "
                    "VARCHAR(120) NOT NULL DEFAULT ''"
                )
            )
        conn.execute(
            text("CREATE INDEX IF NOT EXISTS idx_alerts_location ON alerts(location)")
        )


def _migrate_token_version_column() -> None:
    """Add the ``token_version`` column to existing ``users`` tables (F-04).

    Existing databases predate token revocation; add the column defaulting to
    0 so existing tokens (which carry no version) are treated as version 0 and
    remain valid until the user logs out.
    """
    with engine.begin() as conn:
        cols = {
            row[1]
            for row in conn.execute(text("PRAGMA table_info(users)")).all()
        }
        if "token_version" in cols:
            return
        conn.execute(
            text("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0")
        )


def _migrate_fts_delete_trigger() -> None:
    """Fix the FTS AFTER DELETE trigger (F-15).

    The original ``frames_fts_ad`` trigger referenced ``new.caption``, but a
    DELETE trigger only has ``old``. This made any frame deletion raise
    "no such column: new.caption". Drop and recreate the trigger with the
    correct ``old.caption`` reference.
    """
    with engine.begin() as conn:
        triggers = {
            row[0]
            for row in conn.execute(
                text("SELECT name FROM sqlite_master WHERE type='trigger'")
            ).all()
        }
        if f"{FTS_TABLE}_ad" not in triggers:
            return
        conn.execute(text(f"DROP TRIGGER IF EXISTS {FTS_TABLE}_ad"))
        conn.execute(
            text(
                f"CREATE TRIGGER {FTS_TABLE}_ad AFTER DELETE ON frames BEGIN "
                f"DELETE FROM {FTS_TABLE} WHERE frame_id = old.id; END;"
            )
        )


def init_db() -> None:
    """Create all tables, the FTS5 index, triggers and secondary indexes."""
    Base.metadata.create_all(bind=engine)
    _migrate_alert_location_column()
    with engine.begin() as conn:
        conn.execute(text(_FTS_DDL))
        for name, ddl in _TRIGGERS + _OBJ_TRIGGERS:
            conn.execute(text(ddl))
        for ddl in _EXTRA_INDEXES:
            conn.execute(text(ddl))
    _migrate_user_id_column()
    _migrate_token_version_column()
    _migrate_fts_delete_trigger()


def fts_available() -> bool:
    """Return True when SQLite was compiled with FTS5 support."""
    try:
        with engine.connect() as conn:
            conn.execute(text(f"SELECT count(*) FROM pragma_table_info('{FTS_TABLE}')"))
        return True
    except Exception:
        return False
