"""Pytest suite for the Drone Security Analyst backend.

Tests run against a temporary SQLite database (test_db.sqlite) and cover:
auth, monitoring/telemetry simulation, video upload + frame extraction,
FTS5 frame indexing, event detection/correlation, alert generation,
analyst agent chat/summarize, and persistence across connections.

Run from the backend directory:
    DATABASE_URL="sqlite:///$(pwd)/../data/database/test_db.sqlite" pytest tests/ -v
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Use a dedicated test database before importing the app.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_TEST_DB = _PROJECT_ROOT / "data" / "database" / "test_db.sqlite"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB}"

from app.main import app  # noqa: E402

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def _fresh_db():
    """Create a clean test database before the module and remove it after."""
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(_TEST_DB) + suffix)
        if p.exists():
            p.unlink()
    # Force table creation via the startup handler.
    from app.database.init_db import init_db

    init_db()
    yield
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(_TEST_DB) + suffix)
        if p.exists():
            p.unlink()


@pytest.fixture(scope="module")
def token():
    """Register and return an auth token for a test user."""
    payload = {"email": "pytest@aerosentinel.dev", "password": "pytest-pass-1"}
    resp = client.post("/api/auth/register", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()["access_token"]


@pytest.fixture(scope="module")
def auth(token):
    return {"Authorization": f"Bearer {token}"}


# --------------------------------------------------------------------------
# Health & auth
# --------------------------------------------------------------------------


class TestHealth:
    def test_health_ok(self):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["telemetry_simulated"] is True

    def test_openapi_documented(self):
        resp = client.get("/openapi.json")
        assert resp.status_code == 200
        paths = resp.json()["paths"]
        assert len(paths) >= 30


class TestAuth:
    def test_register_returns_token(self, auth):
        resp = client.get("/api/auth/me", headers=auth)
        assert resp.status_code == 200
        assert resp.json()["email"] == "pytest@aerosentinel.dev"

    def test_duplicate_registration_conflicts(self):
        resp = client.post(
            "/api/auth/register",
            json={"email": "pytest@aerosentinel.dev", "password": "another-pass"},
        )
        assert resp.status_code == 409

    def test_login_success(self):
        resp = client.post(
            "/api/auth/login",
            json={"email": "pytest@aerosentinel.dev", "password": "pytest-pass-1"},
        )
        assert resp.status_code == 200
        assert resp.json()["access_token"]

    def test_login_wrong_password(self):
        resp = client.post(
            "/api/auth/login",
            json={"email": "pytest@aerosentinel.dev", "password": "wrong-password"},
        )
        assert resp.status_code == 401

    def test_protected_route_requires_auth(self):
        resp = client.get("/api/monitoring/sessions")
        assert resp.status_code == 401

    def test_invalid_token_rejected(self):
        resp = client.get(
            "/api/monitoring/sessions",
            headers={"Authorization": "Bearer not-a-real-token"},
        )
        assert resp.status_code == 401


# --------------------------------------------------------------------------
# Monitoring & telemetry simulation
# --------------------------------------------------------------------------


class TestMonitoring:
    @pytest.fixture(autouse=True)
    def _ensure_no_running_simulation(self, auth):
        """The telemetry simulator is a process-wide singleton; stop any
        running simulation before each test so start can succeed."""
        try:
            client.post("/api/monitoring/stop", headers=auth)
        except Exception:
            pass
        yield

    def _start(self, auth, name="pytest-session"):
        resp = client.post(
            "/api/monitoring/start",
            json={"name": name, "drone_id": "pytest-drone"},
            headers=auth,
        )
        assert resp.status_code == 200, resp.text
        return resp.json()["session"]["id"]

    def test_start_monitoring(self, auth):
        sid = self._start(auth, "pytest-perimeter")
        assert sid

    def test_status_reports_simulated_telemetry(self, auth):
        self._start(auth, "pytest-status")
        resp = client.get("/api/monitoring/status", headers=auth)
        assert resp.status_code == 200
        data = resp.json()
        assert data["active"] is True
        assert data["latest_telemetry"] is not None
        assert "SIMULATED" in data["simulation_label"]

    def test_sessions_persisted(self, auth):
        self._start(auth, "pytest-sessions")
        resp = client.get("/api/monitoring/sessions", headers=auth)
        assert resp.status_code == 200
        sessions = resp.json()
        assert len(sessions) >= 1
        assert any(s["name"] == "pytest-sessions" for s in sessions)

    def test_pause_resume(self, auth):
        self._start(auth, "pytest-pause")
        assert client.post("/api/monitoring/pause", headers=auth).status_code == 200
        resp = client.get("/api/monitoring/status", headers=auth)
        assert resp.json()["active"] is False
        assert client.post("/api/monitoring/resume", headers=auth).status_code == 200
        assert client.get("/api/monitoring/status", headers=auth).json()["active"] is True

    def test_stop(self, auth):
        self._start(auth, "pytest-stop")
        resp = client.post("/api/monitoring/stop", headers=auth)
        assert resp.status_code == 200
        assert client.get("/api/monitoring/status", headers=auth).json()["active"] is False


# --------------------------------------------------------------------------
# Video upload + frame extraction + FTS5 indexing
# --------------------------------------------------------------------------


class TestVideoProcessing:
    @pytest.fixture(scope="class")
    def session_id(self, auth):
        # The telemetry simulator is a singleton; stop any leftover
        # simulation before starting a fresh session.
        try:
            client.post("/api/monitoring/stop", headers=auth)
        except Exception:
            pass
        resp = client.post(
            "/api/monitoring/start",
            json={"name": "pytest-yard", "drone_id": "pytest-drone-2"},
            headers=auth,
        )
        assert resp.status_code == 200, resp.text
        sessions = client.get("/api/monitoring/sessions", headers=auth).json()
        return sessions[0]["id"]

    @pytest.fixture(scope="class")
    def video_id(self, auth, session_id):
        video_file = _PROJECT_ROOT / "data" / "demo_videos" / "yard_surveillance.mp4"
        assert video_file.exists(), f"demo video missing: {video_file}"
        with open(video_file, "rb") as f:
            resp = client.post(
                "/api/videos/upload",
                files={"file": ("yard_surveillance.mp4", f, "video/mp4")},
                data={"session_id": session_id},
                headers=auth,
            )
        assert resp.status_code == 201, resp.text
        vid = resp.json()["id"]
        # H6: processing is now backgrounded -> 202 Accepted. Poll status
        # until it completes (TestClient runs background tasks to completion).
        resp = client.post(
            f"/api/videos/{vid}/process",
            json={"sample_interval_seconds": 2},
            headers=auth,
        )
        assert resp.status_code == 202, resp.text
        status = None
        for _ in range(60):
            status = client.get(f"/api/videos/{vid}/status", headers=auth).json()
            if status["processing_status"] in ("completed", "failed"):
                break
            time.sleep(0.5)
        assert status is not None and status["processing_status"] == "completed", status
        assert status["frames_processed"] > 0
        return vid

    def test_video_listed(self, auth, video_id):
        resp = client.get("/api/videos", params={"session_id": None}, headers=auth)
        assert resp.status_code == 200
        ids = [v["id"] for v in resp.json()]
        assert video_id in ids

    def test_frames_extracted(self, auth, video_id):
        resp = client.get("/api/frames", params={"video_id": video_id, "limit": 100}, headers=auth)
        assert resp.status_code == 200
        frames = resp.json()
        assert len(frames) > 0
        assert all(f["video_id"] == video_id for f in frames)

    def test_frame_image_served(self, auth, video_id):
        frame_id = client.get(
            "/api/frames", params={"video_id": video_id, "limit": 1}, headers=auth
        ).json()[0]["id"]
        resp = client.get(f"/api/frames/{frame_id}/image", headers=auth)
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("image/")

    def test_fts5_full_text_search(self, auth, video_id):
        # Search for a plausible object description keyword.
        found = False
        for term in ("vehicle", "truck", "person", "camera", "gate"):
            resp = client.get(
                "/api/frames/search",
                params={"query": term, "limit": 10},
                headers=auth,
            )
            assert resp.status_code == 200, resp.text
            results = resp.json()
            if results:
                found = True
                assert results[0]["frame"]["id"]
                assert results[0]["match_type"] in ("fts", "structured")
        assert found, "FTS5 full-text search returned no results for common terms"

    def test_frame_detail(self, auth, video_id):
        frame_id = client.get(
            "/api/frames", params={"video_id": video_id, "limit": 1}, headers=auth
        ).json()[0]["id"]
        resp = client.get(f"/api/frames/{frame_id}", headers=auth)
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == frame_id
        assert isinstance(data["objects"], list)


# --------------------------------------------------------------------------
# Simulated scenarios -> events -> alerts
# --------------------------------------------------------------------------


class TestScenariosEventsAlerts:
    @pytest.fixture(scope="class")
    def loitering_session(self, auth):
        resp = client.post(
            "/api/videos/simulate",
            json={"scenario": "midnight_loitering"},
            headers=auth,
        )
        assert resp.status_code == 201, resp.text
        return resp.json()["session_id"]

    def test_every_alert_rule_has_a_recommended_action(self):
        from app.services.alert_engine import ALERT_RULES

        assert ALERT_RULES
        assert all(len(rule) == 4 and rule[3].strip() for rule in ALERT_RULES.values())

    def test_scenario_frames_labelled_simulated(self, auth, loitering_session):
        frames = client.get(
            "/api/frames", params={"session_id": loitering_session, "limit": 20}, headers=auth
        )
        assert frames.status_code == 200
        data = frames.json()
        assert len(data) > 0
        assert any(f.get("metadata", {}).get("simulated") for f in data)

    def test_events_detected(self, auth, loitering_session):
        resp = client.get("/api/events", params={"session_id": loitering_session}, headers=auth)
        assert resp.status_code == 200
        events = resp.json()
        assert len(events) >= 1
        categories = {e["category"] for e in events}
        assert "loitering" in categories or "restricted_zone" in categories

    def test_alerts_generated_from_events(self, auth, loitering_session):
        resp = client.get("/api/alerts", params={"session_id": loitering_session}, headers=auth)
        assert resp.status_code == 200
        alerts = resp.json()
        assert len(alerts) >= 1
        for a in alerts:
            # Every alert must reference evidence: observations + rule.
            assert a["evidence"], f"alert {a['id']} has no evidence"
            assert "event_evidence" in a["evidence"]
            assert a["evidence"].get("recommended_action"), (
                f"alert {a['id']} has no recommended action"
            )

    def test_alert_acknowledge(self, auth, loitering_session):
        alerts = client.get("/api/alerts", params={"session_id": loitering_session}, headers=auth).json()
        alert_id = alerts[0]["id"]
        resp = client.post(f"/api/alerts/{alert_id}/acknowledge", headers=auth)
        assert resp.status_code == 200
        after = client.get("/api/alerts", params={"session_id": loitering_session}, headers=auth).json()
        target = next(a for a in after if a["id"] == alert_id)
        assert target["acknowledged"] is True

    def test_recent_same_rule_and_location_refreshes_existing_alert(self, loitering_session):
        """A repeated rule/location within the cooldown refreshes one alert."""
        from app.database.db import SessionLocal
        from app.database.models import Alert, Event
        from app.services.alert_engine import create_alert_for_event

        location = "cooldown_test_gate"
        now = datetime.now(timezone.utc)
        with SessionLocal() as db:
            first_event = Event(
                session_id=loitering_session,
                category="loitering",
                start_time=now,
                end_time=now,
                location=location,
                description="First loitering observation.",
                severity="high",
                evidence={"frame_ids": ["first-frame"]},
            )
            db.add(first_event)
            db.commit()
            db.refresh(first_event)
            first_alert = create_alert_for_event(db, first_event)

            second_event = Event(
                session_id=loitering_session,
                category="loitering",
                start_time=now,
                end_time=now,
                location=location,
                description="Updated loitering observation.",
                severity="high",
                evidence={"frame_ids": ["second-frame"]},
            )
            db.add(second_event)
            db.commit()
            db.refresh(second_event)
            second_alert = create_alert_for_event(db, second_event)

            assert first_alert is not None and second_alert is not None
            assert second_alert.id == first_alert.id
            assert "Updated loitering observation" in second_alert.message
            assert second_alert.evidence["event_evidence"]["frame_ids"] == ["second-frame"]
            assert second_alert.evidence["recommended_action"]
            count = db.query(Alert).filter_by(
                session_id=loitering_session, location=location
            ).count()
            assert count == 1

    def test_cooldown_keeps_distinct_drone_rules_separate(self, loitering_session):
        """Low-battery and high-altitude alerts share a display category but
        are distinct rules and must not suppress each other."""
        from app.database.db import SessionLocal
        from app.database.models import Alert, Event
        from app.services.alert_engine import create_alert_for_event

        location = "cooldown_drone_test_zone"
        now = datetime.now(timezone.utc)
        with SessionLocal() as db:
            alerts = []
            for category, description in (
                ("drone_safety_low_battery", "Battery is low."),
                ("drone_safety_high_altitude", "Altitude is high."),
            ):
                event = Event(
                    session_id=loitering_session,
                    category=category,
                    start_time=now,
                    end_time=now,
                    location=location,
                    description=description,
                    severity="high",
                    evidence={"rule": category},
                )
                db.add(event)
                db.commit()
                db.refresh(event)
                alerts.append(create_alert_for_event(db, event))

            assert alerts[0] is not None and alerts[1] is not None
            assert alerts[0].id != alerts[1].id
            assert alerts[0].evidence["recommended_action"] != alerts[1].evidence["recommended_action"]
            count = db.query(Alert).filter_by(
                session_id=loitering_session, location=location
            ).count()
            assert count == 2


class TestTextFrameInjection:
    @pytest.fixture(scope="class")
    def session_id(self, auth):
        resp = client.post(
            "/api/videos/simulate",
            json={"scenario": "normal_activity"},
            headers=auth,
        )
        assert resp.status_code == 201, resp.text
        return resp.json()["session_id"]

    def test_injection_triggers_alert_and_is_searchable(self, auth, session_id):
        payload = {
            "session_id": session_id,
            "description": "Person near garage during silver comet emergency drill",
            "location": "garage",
            "timestamp": "2026-01-01T12:00:00Z",
        }
        resp = client.post("/api/videos/inject-frame", json=payload, headers=auth)
        assert resp.status_code == 201, resp.text
        injected = resp.json()
        assert injected["events_generated"] >= 1
        assert "TEXT-INJECTED" in injected["label"]
        assert injected["timestamp"].startswith("2026-01-01T12:00:00")

        frame_resp = client.get(f"/api/frames/{injected['frame_id']}", headers=auth)
        assert frame_resp.status_code == 200, frame_resp.text
        frame = frame_resp.json()
        assert frame["caption"] == payload["description"]
        assert frame["location"] == "garage"
        assert frame["metadata"]["vision_provider"] == "text_injection"
        assert frame["metadata"]["simulated"] is True
        assert any(obj["category"] == "person" for obj in frame["objects"])

        events = client.get(
            "/api/events", params={"session_id": session_id}, headers=auth
        ).json()
        restricted = next(e for e in events if e["category"] == "restricted_zone_entry")
        assert injected["frame_id"] in restricted["evidence"]["frame_ids"]

        alerts = client.get(
            "/api/alerts", params={"session_id": session_id}, headers=auth
        ).json()
        alert = next(a for a in alerts if a["category"] == "restricted_zone_entry")
        assert alert["location"] == "garage"
        assert alert["evidence"]["recommended_action"]

        search = client.get(
            "/api/frames/search",
            params={"query": "silver comet", "session_id": session_id},
            headers=auth,
        )
        assert search.status_code == 200, search.text
        assert any(r["frame"]["id"] == injected["frame_id"] for r in search.json())


class TestAlertLocationMigration:
    def test_adds_location_column_to_legacy_alert_table(self, tmp_path, monkeypatch):
        from importlib import import_module
        from sqlalchemy import create_engine, text

        db_init = import_module("app.database.init_db")
        legacy_engine = create_engine(f"sqlite:///{tmp_path / 'legacy.sqlite'}")
        monkeypatch.setattr(db_init, "engine", legacy_engine)
        try:
            with legacy_engine.begin() as conn:
                conn.execute(
                    text("CREATE TABLE alerts (id VARCHAR(32) PRIMARY KEY, category VARCHAR(64))")
                )
                conn.execute(text("INSERT INTO alerts (id, category) VALUES ('legacy', 'loitering')"))

            db_init._migrate_alert_location_column()

            with legacy_engine.connect() as conn:
                columns = {row[1] for row in conn.execute(text("PRAGMA table_info(alerts)"))}
                location = conn.execute(
                    text("SELECT location FROM alerts WHERE id = 'legacy'")
                ).scalar_one()
                indexes = {
                    row[1]
                    for row in conn.execute(text("PRAGMA index_list(alerts)"))
                }
            assert "location" in columns
            assert location == ""
            assert "idx_alerts_location" in indexes
        finally:
            legacy_engine.dispose()


# --------------------------------------------------------------------------
# AI analyst
# --------------------------------------------------------------------------


class TestAnalyst:
    def test_chat_returns_rule_grounded_alert_recommendation(self, auth):
        """Recommendation answers must be sourced from persisted alert evidence."""
        sid = client.post(
            "/api/videos/simulate",
            json={"scenario": "drone_safety"},
            headers=auth,
        ).json()["session_id"]
        resp = client.post(
            "/api/analyst/chat",
            json={
                "session_id": sid,
                "question": "What action is recommended for the low-battery drone safety alert?",
            },
            headers=auth,
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert "return-to-home" in data["answer"].lower()
        assert "recommended action" in data["answer"].lower()
        assert any(call["tool"] == "get_alerts" for call in data["tool_calls"])

    def test_chat_returns_answer(self, auth):
        resp = client.post(
            "/api/analyst/chat",
            json={"session_id": None, "question": "What security alerts were raised?"},
            headers=auth,
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert "answer" in data
        assert isinstance(data["answer"], str) and len(data["answer"]) > 0

    def test_conversations_persisted(self, auth):
        resp = client.get("/api/analyst/conversations", headers=auth)
        assert resp.status_code == 200
        conversations = resp.json()
        assert len(conversations) >= 1

    def test_summarize_returns_evidence(self, auth):
        # Start a session, run a scenario, then summarize it.
        sid = client.post(
            "/api/videos/simulate",
            json={"scenario": "repeated_vehicle"},
            headers=auth,
        ).json()["session_id"]
        resp = client.post("/api/analyst/summarize", json={"session_id": sid}, headers=auth)
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["session_id"] == sid
        evidence = data.get("evidence", {})
        assert "frames_processed" in evidence
        assert "alert_count" in evidence


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------


class TestDashboard:
    def test_dashboard_summary(self, auth):
        resp = client.get("/api/dashboard/summary", headers=auth)
        assert resp.status_code == 200
        data = resp.json()
        assert "total_frames" in data
        assert "total_alerts" in data
        assert "total_events" in data


# --------------------------------------------------------------------------
# Persistence (DB-backed, not in-memory)
# --------------------------------------------------------------------------


class TestPersistence:
    def test_records_survive_new_connection(self, auth):
        """Data must be readable through a fresh DB connection (not memory)."""
        from app.database.db import SessionLocal
        from app.database.models import User

        db = SessionLocal()
        try:
            user = db.query(User).filter(User.email == "pytest@aerosentinel.dev").first()
            assert user is not None, "user not persisted in the database"
            assert user.password_hash != user.password_hash[:0]  # hash exists
        finally:
            db.close()

    def test_db_file_exists(self):
        assert _TEST_DB.exists(), "test database file should be created on disk"


# --------------------------------------------------------------------------
# Simulated scenario coverage
# --------------------------------------------------------------------------


class TestAllScenarios:
    @pytest.mark.parametrize(
        "scenario",
        ["normal_activity", "repeated_vehicle", "midnight_loitering", "restricted_zone", "drone_safety"],
    )
    def test_scenario_loads(self, auth, scenario):
        resp = client.post(
            "/api/videos/simulate",
            json={"scenario": scenario},
            headers=auth,
        )
        assert resp.status_code == 201, resp.text
        body = resp.json()
        # drone_safety is a telemetry-only scenario (0 frames by design);
        # the frame-based scenarios always create at least one frame.
        if scenario != "drone_safety":
            assert body["frames_created"] >= 1
        assert "SIMULATED" in body["label"].upper()
        time.sleep(0.05)


# --------------------------------------------------------------------------
# Verification-report fixes: F-03 (timezone rule), F-04 (token revocation),
# M12 (simulator timestamps)
# --------------------------------------------------------------------------


class TestF03TimezoneRule:
    def test_normal_activity_produces_no_alert(self, auth):
        """F-03: normal_activity is anchored to daytime local time, so the
        high-risk (22:00-06:00 local) rule must not fire regardless of when
        the test runs (previously it falsely fired using the UTC hour)."""
        sid = client.post(
            "/api/videos/simulate",
            json={"scenario": "normal_activity"},
            headers=auth,
        ).json()["session_id"]
        alerts = client.get("/api/alerts", params={"session_id": sid}, headers=auth).json()
        assert alerts == [], f"normal activity should raise no alerts, got {alerts}"

    def test_midnight_loitering_fires_time_window(self, auth):
        """F-03: the midnight scenario is anchored to 00:05 local, inside the
        high-risk window, so unusual_time_activity must fire."""
        sid = client.post(
            "/api/videos/simulate",
            json={"scenario": "midnight_loitering"},
            headers=auth,
        ).json()["session_id"]
        alerts = client.get("/api/alerts", params={"session_id": sid}, headers=auth).json()
        cats = {a["category"] for a in alerts}
        assert "unusual_time_activity" in cats, f"expected unusual_time_activity alert, got {cats}"

    def test_session_targeted_scenario_uses_nearby_clock_without_losing_rule_time(self, auth):
        """A shared-session scenario stays on a nearby local date and keeps its
        fixed local hour, so replay time is readable and deterministic rules fire."""
        from zoneinfo import ZoneInfo

        from app.core.config import settings
        from app.database.db import SessionLocal
        from app.database.models import MonitoringSession

        user_id = client.get("/api/auth/me", headers=auth).json()["id"]
        anchor = datetime(2026, 12, 2, 6, 0, tzinfo=timezone.utc)  # 11:30 in Hyderabad
        local_anchor = anchor.astimezone(ZoneInfo(settings.property_timezone))
        with SessionLocal() as db:
            session = MonitoringSession(
                user_id=user_id,
                name="shared-clock-regression",
                drone_id="DRN-SIM-001",
                status="stopped",
                start_time=anchor,
                end_time=anchor,
            )
            db.add(session)
            db.commit()
            db.refresh(session)
            session_id = session.id

        loaded = client.post(
            "/api/videos/simulate",
            json={"scenario": "midnight_loitering", "session_id": session_id},
            headers=auth,
        )
        assert loaded.status_code == 201, loaded.text
        timeline = client.get(f"/api/patrol/{session_id}/timeline", headers=auth)
        assert timeline.status_code == 200, timeline.text
        frames = timeline.json()["frames"]
        assert len(frames) == 4
        for frame in frames:
            ts = datetime.fromisoformat(frame["timestamp"])
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            local_ts = ts.astimezone(ZoneInfo(settings.property_timezone))
            assert local_ts.date() == local_anchor.date()
            assert (local_ts.hour, local_ts.minute) in {(0, 5), (0, 6), (0, 7), (0, 8)}

        alerts = client.get("/api/alerts", params={"session_id": session_id}, headers=auth).json()
        assert "unusual_time_activity" in {alert["category"] for alert in alerts}


class TestF04TokenRevocation:
    def test_logout_revokes_token(self):
        """F-04: after logout, the previously issued token must be rejected."""
        payload = {"email": "revoke@aerosentinel.dev", "password": "revoke-pass-1"}
        reg = client.post("/api/auth/register", json=payload)
        assert reg.status_code == 201, reg.text
        token = reg.json()["access_token"]
        auth = {"Authorization": f"Bearer {token}"}

        # Token works before logout.
        assert client.get("/api/auth/me", headers=auth).status_code == 200

        # Logout bumps the token version -> revocation.
        assert client.post("/api/auth/logout", headers=auth).status_code == 200

        # The same token is now rejected.
        resp = client.get("/api/auth/me", headers=auth)
        assert resp.status_code == 401, f"token should be revoked after logout, got {resp.status_code}"

    def test_new_login_after_logout_works(self):
        """F-04: a fresh login after logout issues a valid new token."""
        payload = {"email": "relogin@aerosentinel.dev", "password": "relogin-pass-1"}
        reg = client.post("/api/auth/register", json=payload)
        assert reg.status_code == 201, reg.text
        token = reg.json()["access_token"]
        auth = {"Authorization": f"Bearer {token}"}
        client.post("/api/auth/logout", headers=auth)
        assert client.get("/api/auth/me", headers=auth).status_code == 401

        login = client.post("/api/auth/login", json=payload)
        assert login.status_code == 200, login.text
        new_token = login.json()["access_token"]
        new_auth = {"Authorization": f"Bearer {new_token}"}
        assert client.get("/api/auth/me", headers=new_auth).status_code == 200

    def test_delete_account_removes_user(self):
        """F-15: deleting an account removes the user and all owned data."""
        payload = {"email": "delete-me@aerosentinel.dev", "password": "delete-pass-1"}
        reg = client.post("/api/auth/register", json=payload)
        assert reg.status_code == 201, reg.text
        token = reg.json()["access_token"]
        auth = {"Authorization": f"Bearer {token}"}
        sid = client.post(
            "/api/videos/simulate",
            json={"scenario": "repeated_vehicle"},
            headers=auth,
        ).json()["session_id"]

        resp = client.delete("/api/auth/account", headers=auth)
        assert resp.status_code == 204, resp.text
        assert client.get("/api/auth/me", headers=auth).status_code == 401
        assert client.get("/api/events", params={"session_id": sid}, headers=auth).status_code == 401
        rereg = client.post("/api/auth/register", json=payload)
        assert rereg.status_code == 201, rereg.text

    def test_delete_account_removes_tracks_conversations_and_owned_files(self, tmp_path):
        """Deletion removes FK-dependent rows and only files within owned roots."""
        from app.core.config import settings
        from app.database.db import SessionLocal
        from app.database.models import (
            AgentConversation,
            AgentMessage,
            Frame,
            MonitoringSession,
            ObjectTrack,
            Video,
        )

        payload = {"email": "delete-owned@aerosentinel.dev", "password": "delete-owned-1"}
        reg = client.post("/api/auth/register", json=payload)
        assert reg.status_code == 201, reg.text
        user_id = reg.json()["user"]["id"]
        auth = {"Authorization": f"Bearer {reg.json()['access_token']}"}
        session_response = client.post(
            "/api/monitoring/start",
            json={"name": "delete-owned-session", "drone_id": "delete-drone"},
            headers=auth,
        )
        assert session_response.status_code == 200, session_response.text
        sid = session_response.json()["session"]["id"]

        video_path = settings.video_dir / f"delete-owned-{user_id}.mp4"
        image_path = settings.frame_dir / f"delete-owned-{user_id}.jpg"
        external_path = tmp_path / f"external-evidence-{user_id}.jpg"
        video_path.write_bytes(b"owned demo upload")
        image_path.write_bytes(b"owned frame evidence")
        external_path.write_bytes(b"not under an application-owned root")
        now = datetime.now(timezone.utc)
        db = SessionLocal()
        try:
            video = Video(
                session_id=sid,
                filename=video_path.name,
                storage_path=str(video_path),
                sample_interval=2.0,
                processing_status="completed",
            )
            db.add(video)
            db.flush()
            frame = Frame(
                video_id=video.id,
                session_id=sid,
                frame_number=1,
                timestamp=now,
                image_path=str(image_path),
                caption="deletion evidence",
                location="test",
            )
            db.add(frame)
            db.flush()
            db.add(
                Frame(
                    video_id=video.id,
                    session_id=sid,
                    frame_number=2,
                    timestamp=now,
                    image_path=str(external_path),
                    caption="external path preservation test",
                    location="test",
                )
            )
            db.add(
                ObjectTrack(
                    session_id=sid,
                    video_id=video.id,
                    track_id=f"delete-track-{user_id}",
                    category="person",
                    description="test person",
                    first_seen=now,
                    last_seen=now,
                    first_frame_id=frame.id,
                    last_frame_id=frame.id,
                    matching_method="deterministic",
                    movement_state="stationary",
                    frame_refs=[frame.id],
                )
            )
            conversation = AgentConversation(user_id=user_id, session_id=sid, title="delete me")
            db.add(conversation)
            db.flush()
            db.add(AgentMessage(conversation_id=conversation.id, role="user", content="test"))
            db.commit()
        finally:
            db.close()

        deleted = client.delete("/api/auth/account", headers=auth)
        assert deleted.status_code == 204, deleted.text
        assert not video_path.exists()
        assert not image_path.exists()
        assert external_path.is_file(), "account deletion must not remove files outside owned roots"
        external_path.unlink(missing_ok=True)
        from app.simulation.telemetry_simulator import simulator
        assert simulator.is_running(sid) is False
        db = SessionLocal()
        try:
            assert db.query(ObjectTrack).filter(ObjectTrack.session_id == sid).count() == 0
            assert db.query(AgentConversation).filter(AgentConversation.user_id == user_id).count() == 0
            assert db.query(MonitoringSession).filter(MonitoringSession.id == sid).count() == 0
        finally:
            db.close()


class TestM12SimulatorTimestamps:
    def test_telemetry_timestamps_are_current(self, auth):
        """M12: simulator records must be stamped with wall-clock now, not
        drifting into the past as the session runs."""
        from datetime import datetime, timezone

        client.post("/api/monitoring/stop", headers=auth)
        sid = client.post(
            "/api/monitoring/start",
            json={"name": "m12-ts", "drone_id": "m12-drone"},
            headers=auth,
        ).json()["session"]["id"]
        time.sleep(3)
        client.post("/api/monitoring/stop", headers=auth)

        telemetry = client.get("/api/telemetry", params={"session_id": sid, "limit": 10}, headers=auth).json()["results"]
        assert telemetry, "expected telemetry records"
        now = datetime.now(timezone.utc)
        for row in telemetry:
            ts = datetime.fromisoformat(row["timestamp"])
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            # Records must be recent (within ~2 minutes of now), not drifting
            # into the past as the session ran (M12 bug).
            age = (now - ts).total_seconds()
            assert 0 <= age < 180, f"telemetry timestamp drifts into the past: age={age}s"


# --------------------------------------------------------------------------
# Real LangChain agent (Part I)
# --------------------------------------------------------------------------


class TestLangChainAgent:
    @pytest.fixture(scope="class")
    def loitering_session(self, auth):
        resp = client.post(
            "/api/videos/simulate",
            json={"scenario": "midnight_loitering"},
            headers=auth,
        )
        assert resp.status_code == 201, resp.text
        return resp.json()["session_id"]

    def test_langchain_tools_are_real_langchain_objects(self):
        """The agent must use real LangChain @tool objects, not JSON schemas."""
        from app.agent.langchain_agent import _make_langchain_tools
        from langchain_core.tools import BaseTool

        from app.database.db import SessionLocal

        db = SessionLocal()
        try:
            tools = _make_langchain_tools(db, user_id="test-user", session_id=None)
            assert len(tools) == 8
            for t in tools:
                assert isinstance(t, BaseTool), f"{t.name} is not a LangChain tool"
                assert t.name, "tool must have a name"
                assert t.description, "tool must have a description"
        finally:
            db.close()

    def test_langchain_agent_reports_backend(self):
        """The agent must truthfully report its backend."""
        from app.agent.langchain_agent import langchain_agent

        # No LLM key configured in tests -> deterministic planner.
        assert langchain_agent.backend.startswith(("deterministic", "langchain"))

    def test_langchain_agent_chat_works_offline(self, auth):
        """The LangChain agent must answer using the deterministic planner
        when no LLM key is configured (offline reproducibility)."""
        resp = client.post(
            "/api/analyst/chat",
            json={"question": "What objects were detected?"},
            headers=auth,
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert "answer" in data
        assert data["answer"]
        # Backend must be truthfully disclosed.
        assert data["model_backend"].startswith(("deterministic", "langchain"))

    def test_langchain_agent_cites_evidence(self, auth, loitering_session):
        """LangChain agent answers must be grounded in DB records."""
        sid = loitering_session
        resp = client.post(
            "/api/analyst/chat",
            json={"question": "What events were recorded?", "session_id": sid},
            headers=auth,
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert "event" in data["answer"].lower() or "recorded" in data["answer"].lower()


# --------------------------------------------------------------------------
# Simulated live patrol streaming (Part B)
# --------------------------------------------------------------------------


class TestPatrolStreamLifecycle:
    @pytest.fixture(autouse=True)
    def _stop_any(self, auth):
        try:
            client.post("/api/patrol-stream/stop", headers=auth)
        except Exception:
            pass
        yield
        try:
            client.post("/api/patrol-stream/stop", headers=auth)
        except Exception:
            pass

    def _session(self, auth, name="patrol-test"):
        client.post("/api/monitoring/stop", headers=auth)
        resp = client.post(
            "/api/monitoring/start",
            json={"name": name, "drone_id": "patrol-drone"},
            headers=auth,
        )
        assert resp.status_code == 200, resp.text
        return resp.json()["session"]["id"]

    def test_event_correlation_normalizes_sqlite_naive_and_utc_timestamps(self, auth):
        """SQLite-loaded timestamps and fresh aware UTC frame times must coexist."""
        from datetime import timedelta

        from app.database.db import SessionLocal
        from app.database.models import DetectedObject, Frame, Video
        from app.services.event_correlator import EventCorrelator

        sid = self._session(auth, "mixed-timestamp-correlation")
        db = SessionLocal()
        try:
            video = Video(
                session_id=sid,
                filename="mixed-timestamps.mp4",
                storage_path="",
                processing_status="completed",
            )
            db.add(video)
            db.flush()
            prior_time = datetime.now(timezone.utc) - timedelta(seconds=5)
            prior = Frame(
                video_id=video.id,
                session_id=sid,
                frame_number=1,
                timestamp=prior_time.replace(tzinfo=None),
                image_path="/dev/null",
                caption="prior vehicle observation",
                location="main_gate",
            )
            db.add(prior)
            db.flush()
            db.add(DetectedObject(
                frame_id=prior.id,
                category="vehicle",
                description="blue pickup",
                attributes={},
                confidence=None,
            ))
            current = Frame(
                video_id=video.id,
                session_id=sid,
                frame_number=2,
                timestamp=prior_time + timedelta(seconds=1),
                image_path="/dev/null",
                caption="current vehicle observation",
                location="main_gate",
            )
            db.add(current)
            db.flush()
            db.add(DetectedObject(
                frame_id=current.id,
                category="vehicle",
                description="blue pickup",
                attributes={},
                confidence=None,
            ))
            db.flush()

            events = EventCorrelator().correlate_frame(
                db, sid, current, [{"category": "vehicle", "description": "blue pickup"}]
            )
            assert "repeated_vehicle_entry" in {event.category for event in events}
        finally:
            db.close()

    def test_status_reports_simulated_label(self, auth):
        sid = self._session(auth)
        resp = client.get(f"/api/patrol-stream/{sid}/status", headers=auth)
        assert resp.status_code == 200
        data = resp.json()
        assert data["simulated"] is True
        assert "SIMULATED" in data["simulation_label"]
        assert data["state"] == "docked"

    def test_start_pause_resume_stop(self, auth):
        sid = self._session(auth, "patrol-lifecycle")
        # Start requires a video; the demo videos should be available.
        resp = client.post(
            "/api/patrol-stream/start",
            json={"session_id": sid, "sample_interval": 0.5, "speed": 4.0},
            headers=auth,
        )
        assert resp.status_code == 200, f"Bundled demo patrol must start: {resp.text}"
        start_data = resp.json()
        assert start_data["state"] in ("launching", "patrol")
        assert start_data["simulation_label"]

        # Pause and resume must both succeed, not silently skip assertions.
        resp = client.post(f"/api/patrol-stream/{sid}/pause", headers=auth)
        assert resp.status_code == 200, resp.text
        assert resp.json()["state"] == "paused"

        resp = client.post(f"/api/patrol-stream/{sid}/resume", headers=auth)
        assert resp.status_code == 200, resp.text
        assert resp.json()["state"] in ("patrol", "returning")

        # Stop
        resp = client.post(f"/api/patrol-stream/{sid}/stop", headers=auth)
        assert resp.status_code == 200
        assert resp.json()["state"] == "docked"

    def test_mjpeg_stream_headers(self, auth):
        sid = self._session(auth, "patrol-mjpeg")
        resp = client.get(f"/api/patrol-stream/{sid}/stream", headers=auth)
        assert resp.status_code == 200
        assert "multipart/x-mixed-replace" in resp.headers["content-type"]
        assert "SIMULATED" in resp.headers.get("x-simulation-label", "")
        assert resp.headers.get("referrer-policy") == "no-referrer"

    def test_short_lived_stream_token_is_bound_to_session(self, auth):
        sid = self._session(auth, "patrol-stream-token")
        token_response = client.get(f"/api/patrol-stream/{sid}/stream-token", headers=auth)
        assert token_response.status_code == 200, token_response.text
        token = token_response.json()["url"].split("token=", 1)[1]
        assert token
        unauthenticated = client.get(f"/api/patrol-stream/{sid}/stream")
        assert unauthenticated.status_code == 401
        allowed = client.get(f"/api/patrol-stream/{sid}/stream", params={"token": token})
        assert allowed.status_code == 200, allowed.text
        assert "multipart/x-mixed-replace" in allowed.headers["content-type"]
        wrong_session = client.get(
            "/api/patrol-stream/another-session/stream", params={"token": token}
        )
        assert wrong_session.status_code == 401

    def test_patrol_persists_queryable_frame_image_and_video_link(self, auth):
        sid = self._session(auth, "patrol-evidence")
        started = client.post(
            "/api/patrol-stream/start",
            json={"session_id": sid, "sample_interval": 0.25, "speed": 1.0},
            headers=auth,
        )
        assert started.status_code == 200, started.text
        try:
            deadline = time.monotonic() + 12
            frames = []
            while time.monotonic() < deadline:
                response = client.get(
                    "/api/frames", params={"session_id": sid, "limit": 10}, headers=auth
                )
                assert response.status_code == 200, response.text
                frames = response.json()
                if frames:
                    break
                time.sleep(0.1)
            assert frames, "patrol worker must persist at least one frame"
            frame = frames[0]
            assert frame["video_id"], "patrol frames must reference a persisted Video row"
            assert frame["metadata"]["source_type"] == "prerecorded_video_replay"
            assert Path(frame["image_path"]).is_file(), "analysis image must be retained as evidence"
            image = client.get(f"/api/frames/{frame['id']}/image", headers=auth)
            assert image.status_code == 200, image.text
            assert image.headers["content-type"].startswith("image/")
        finally:
            client.post(f"/api/patrol-stream/{sid}/stop", headers=auth)

    def test_pause_freezes_patrol_clock(self, auth):
        sid = self._session(auth, "patrol-pause-clock")
        started = client.post(
            "/api/patrol-stream/start",
            json={"session_id": sid, "sample_interval": 0.25, "speed": 1.0},
            headers=auth,
        )
        assert started.status_code == 200, started.text
        try:
            time.sleep(0.35)
            paused = client.post(f"/api/patrol-stream/{sid}/pause", headers=auth)
            assert paused.status_code == 200, paused.text
            frozen = paused.json()["mission_time_seconds"]
            time.sleep(0.8)
            still_paused = client.get(f"/api/patrol-stream/{sid}/status", headers=auth).json()
            assert still_paused["state"] == "paused"
            assert abs(still_paused["mission_time_seconds"] - frozen) <= 0.05
            resumed = client.post(f"/api/patrol-stream/{sid}/resume", headers=auth)
            assert resumed.status_code == 200, resumed.text
            assert resumed.json()["mission_time_seconds"] <= frozen + 0.05
        finally:
            client.post(f"/api/patrol-stream/{sid}/stop", headers=auth)

    def test_external_video_path_is_rejected(self, auth, tmp_path):
        sid = self._session(auth, "patrol-path-containment")
        outside = tmp_path / "outside.mp4"
        outside.write_bytes(b"not a video")
        response = client.post(
            "/api/patrol-stream/start",
            json={"session_id": sid, "video_path": str(outside)},
            headers=auth,
        )
        assert response.status_code == 400, response.text

    def test_stream_generator_exceeds_60_frames_and_cleans_up(self, monkeypatch):
        from types import SimpleNamespace
        import app.services.patrol_stream as patrol_module
        from app.services.patrol_stream import PatrolStream, STATE_PATROL

        stream = PatrolStream()
        state = stream._get_state("unbounded-stream-test")
        state["state"] = STATE_PATROL
        state["thread"] = SimpleNamespace(is_alive=lambda: True)
        state["latest_frame_jpeg"] = b"jpeg"
        monkeypatch.setattr(patrol_module, "time", SimpleNamespace(sleep=lambda _seconds: None))
        generator = stream.mjpeg_stream("unbounded-stream-test")
        for _ in range(65):
            assert next(generator).startswith(b"--frame\r\n")
        assert state["stream_clients"] == 1
        generator.close()
        assert state["stream_clients"] == 0

    def test_encode_failure_is_cleaned_without_unbound_path(self, monkeypatch):
        import numpy as np
        import app.services.patrol_stream as patrol_module
        from app.services.event_correlator import EventCorrelator
        from app.services.patrol_stream import PatrolStream

        stream = PatrolStream()
        monkeypatch.setattr(patrol_module.cv2, "imencode", lambda *_args, **_kwargs: (False, None))
        stream._process_frame(
            "encoding-failure-test",
            np.zeros((16, 16, 3), dtype=np.uint8),
            1,
            0.0,
            datetime.now(timezone.utc),
            analyzer=object(),
            correlator=EventCorrelator(),
            video_id="unused-video-id",
        )

    def test_frame_image_rejects_sibling_path_prefix(self, auth):
        from app.core.config import settings
        from app.database.db import SessionLocal
        from app.database.models import Frame, Video

        sid = self._session(auth, "frame-path-containment")
        sibling = settings.frame_dir.parent / f"{settings.frame_dir.name}_sibling"
        sibling.mkdir(parents=True, exist_ok=True)
        image_path = sibling / "outside.jpg"
        image_path.write_bytes(b"not an image")
        db = SessionLocal()
        try:
            video = Video(
                session_id=sid,
                filename="path-test.mp4",
                storage_path="",
                sample_interval=2.0,
                processing_status="completed",
            )
            db.add(video)
            db.flush()
            frame = Frame(
                video_id=video.id,
                session_id=sid,
                frame_number=999,
                timestamp=datetime.now(timezone.utc),
                image_path=str(image_path),
                caption="containment test",
                location="test",
            )
            db.add(frame)
            db.commit()
            frame_id = frame.id
        finally:
            db.close()
        try:
            response = client.get(f"/api/frames/{frame_id}/image", headers=auth)
            assert response.status_code == 404
        finally:
            image_path.unlink(missing_ok=True)
            sibling.rmdir()

    def test_cross_user_isolation(self, auth):
        """A second user cannot control another user's patrol."""
        sid = self._session(auth, "patrol-isolation")
        # Register a second user.
        payload = {"email": "intruder@aerosentinel.dev", "password": "intruder-pass-1"}
        resp = client.post("/api/auth/register", json=payload)
        assert resp.status_code == 201, resp.text
        intruder_token = resp.json()["access_token"]
        intruder_auth = {"Authorization": f"Bearer {intruder_token}"}
        # Intruder tries to stop the first user's patrol.
        resp = client.post(f"/api/patrol-stream/{sid}/stop", headers=intruder_auth)
        assert resp.status_code == 404, "cross-user patrol control must be blocked"

    def test_mission_state_machine_validation(self):
        """Invalid transitions are rejected (not just label changes)."""
        from app.services.patrol_stream import PatrolStream, STATE_DOCKED, STATE_PATROL

        stream = PatrolStream()
        sid = "test-state-machine"
        state = stream._get_state(sid)
        # Docked -> Patrol is invalid (must go through Launching).
        stream._transition(state, STATE_PATROL)
        assert state["state"] == STATE_DOCKED, "invalid transition must not take effect"

    def test_reset_clears_mission_clock(self, auth):
        """Reset returns to docked and zeroes frame_index + mission_time."""
        sid = self._session(auth, "patrol-reset")
        resp = client.post(
            "/api/patrol-stream/start",
            json={"session_id": sid, "sample_interval": 0.5, "speed": 4.0},
            headers=auth,
        )
        assert resp.status_code == 200, f"Bundled demo patrol must start: {resp.text}"
        # Let it run a moment to accumulate frame_index / mission_time.
        time.sleep(1.5)
        before = client.get(f"/api/patrol-stream/{sid}/status", headers=auth).json()
        # Reset.
        resp = client.post(f"/api/patrol-stream/{sid}/reset", headers=auth)
        assert resp.status_code == 200, resp.text
        after = resp.json()
        assert after["state"] == "docked"
        assert after["frame_index"] == 0
        assert after["mission_time_seconds"] == 0.0
        assert after["running"] is False
        # Ensure it was actually running before (to prove reset cleared it).
        assert before["frame_index"] > 0 or before["running"] is True, (
            "patrol should have been running before reset"
        )


# --------------------------------------------------------------------------
# ObjectTrack continuity (Part D)
# --------------------------------------------------------------------------


class TestObjectTrack:
    @pytest.fixture(scope="class")
    def loitering_session(self, auth):
        resp = client.post(
            "/api/videos/simulate",
            json={"scenario": "midnight_loitering"},
            headers=auth,
        )
        assert resp.status_code == 201, resp.text
        return resp.json()["session_id"]

    def test_track_model_exists(self):
        """The ObjectTrack model must be registered for track continuity."""
        from app.database.models import ObjectTrack
        from app.database.db import Base

        assert ObjectTrack.__tablename__ == "object_tracks"
        assert ObjectTrack.__tablename__ in Base.metadata.tables

    def test_track_has_provenance_fields(self):
        """Tracks must carry matching_method and movement_state for honesty."""
        from app.database.models import ObjectTrack

        cols = {c.name: c for c in ObjectTrack.__table__.columns}
        assert "track_id" in cols
        assert "matching_method" in cols
        assert "movement_state" in cols
        assert "first_seen" in cols
        assert "last_seen" in cols
        assert "frame_refs" in cols

    def test_deterministic_matching_labelled(self, auth, loitering_session):
        """Deterministic same-session tracking must be labelled deterministic,
        not claimed as cross-camera re-identification."""
        from app.database.db import SessionLocal
        from app.database.models import ObjectTrack
        from sqlalchemy import select

        sid = loitering_session
        db = SessionLocal()
        try:
            tracks = db.execute(
                select(ObjectTrack).where(ObjectTrack.session_id == sid)
            ).scalars().all()
            # Scenario sessions produce person tracks.
            for t in tracks:
                assert t.matching_method in ("deterministic", "probable")
                assert t.first_frame_id
                assert isinstance(t.frame_refs, list)
        finally:
            db.close()


# --------------------------------------------------------------------------
# Timezone edge cases (Priority 1.3): boundary, date rollover, two timezones
# --------------------------------------------------------------------------


class TestTimezoneEdgeCases:
    """Priority 1.3: time-of-day rules must be evaluated in the configured
    property timezone — boundary times, date rollover, and multiple zones."""

    def _in_window(self, ts, tz_name="Asia/Kolkata", window="22:00-06:00"):
        from app.core.config import settings
        from app.services.event_correlator import _in_high_risk_window

        old_tz = settings.property_timezone
        old_win = settings.high_risk_window
        settings.property_timezone = tz_name
        settings.high_risk_window = window
        try:
            return _in_high_risk_window(ts)
        finally:
            settings.property_timezone = old_tz
            settings.high_risk_window = old_win

    def test_window_boundary_start_is_inside(self):
        """22:00:00 local is the start boundary — must be inside the window."""
        from datetime import datetime
        from zoneinfo import ZoneInfo

        kolkata = ZoneInfo("Asia/Kolkata")
        ts = datetime(2026, 12, 21, 22, 0, 0, tzinfo=kolkata)
        assert self._in_window(ts) is True, "22:00 boundary must be inside"

    def test_window_boundary_end_is_outside(self):
        """06:00:00 local is the end boundary — must be outside the window."""
        from datetime import datetime
        from zoneinfo import ZoneInfo

        kolkata = ZoneInfo("Asia/Kolkata")
        ts = datetime(2026, 12, 21, 6, 0, 0, tzinfo=kolkata)
        assert self._in_window(ts) is False, "06:00 boundary must be outside"

    def test_window_boundary_end_minus_one_sec_is_inside(self):
        """05:59:59 local must still be inside the window."""
        from datetime import datetime
        from zoneinfo import ZoneInfo

        kolkata = ZoneInfo("Asia/Kolkata")
        ts = datetime(2026, 12, 21, 5, 59, 59, tzinfo=kolkata)
        assert self._in_window(ts) is True

    def test_date_rollover_wraps_midnight(self):
        """The window wraps midnight: 23:30 and 00:30 are both inside."""
        from datetime import datetime
        from zoneinfo import ZoneInfo

        kolkata = ZoneInfo("Asia/Kolkata")
        ts1 = datetime(2026, 12, 21, 23, 30, 0, tzinfo=kolkata)
        assert self._in_window(ts1) is True
        ts2 = datetime(2026, 12, 22, 0, 30, 0, tzinfo=kolkata)
        assert self._in_window(ts2) is True

    def test_daytime_local_is_outside(self):
        """14:00 local is clearly outside the 22:00-06:00 window."""
        from datetime import datetime
        from zoneinfo import ZoneInfo

        kolkata = ZoneInfo("Asia/Kolkata")
        ts = datetime(2026, 12, 21, 14, 0, 0, tzinfo=kolkata)
        assert self._in_window(ts) is False

    def test_different_timezone_utc(self):
        """Same UTC time maps differently in UTC timezone vs Asia/Kolkata.
        17:00 UTC is 22:30 Kolkata (inside) but 17:00 UTC (outside)."""
        from datetime import datetime, timezone

        ts = datetime(2026, 12, 21, 17, 0, 0, tzinfo=timezone.utc)
        assert self._in_window(ts, tz_name="UTC") is False
        assert self._in_window(ts, tz_name="Asia/Kolkata") is True

    def test_different_timezone_new_york(self):
        """23:00 New York (America/New_York) is inside; zone-independent."""
        from datetime import datetime
        from zoneinfo import ZoneInfo

        ny = ZoneInfo("America/New_York")
        ts = datetime(2026, 12, 21, 23, 0, 0, tzinfo=ny)
        assert self._in_window(ts, tz_name="America/New_York") is True

    def test_no_false_positive_daytime_utc_in_kolkata(self):
        """Regression: a daytime Kolkata observation (04:41 UTC = 10:11 IST)
        must not fire the high-risk rule when evaluated in Kolkata local time."""
        from datetime import datetime, timezone

        ts = datetime(2026, 12, 21, 4, 41, 0, tzinfo=timezone.utc)
        assert self._in_window(ts, tz_name="Asia/Kolkata") is False


# --------------------------------------------------------------------------
# Upload content validation (Priority 1.2)
# --------------------------------------------------------------------------


class TestUploadContentValidation:
    """Priority 1.2: reject malformed/unsupported file content, not just by
    extension. Verify cleanup of partial files after rejection."""

    @pytest.fixture(autouse=True)
    def _session(self, auth):
        client.post("/api/monitoring/stop", headers=auth)
        sid = client.post(
            "/api/monitoring/start",
            json={"name": "upload-validation", "drone_id": "uv-drone"},
            headers=auth,
        ).json()["session"]["id"]
        return sid

    def test_reject_corrupt_video_content(self, auth, _session):
        """A .mp4 file with non-video content must be rejected during
        processing (OpenCV cannot open it), not silently accepted."""
        sid = _session
        # Upload a fake "mp4" with random bytes.
        files = {"file": ("fake.mp4", b"this is not a real video file" * 100, "video/mp4")}
        resp = client.post(
            "/api/videos/upload",
            files=files,
            data={"session_id": sid},
            headers=auth,
        )
        # Upload itself accepts (content validated at processing time).
        assert resp.status_code == 201, resp.text
        video_id = resp.json()["id"]
        # Processing must fail cleanly.
        resp = client.post(f"/api/videos/{video_id}/process", headers=auth)
        assert resp.status_code == 202
        # Wait for background processing to complete/fail.
        import time
        for _ in range(20):
            st = client.get(f"/api/videos/{video_id}/status", headers=auth).json()
            if st["processing_status"] in ("completed", "failed"):
                break
            time.sleep(0.5)
        st = client.get(f"/api/videos/{video_id}/status", headers=auth).json()
        assert st["processing_status"] == "failed", f"corrupt video should fail, got {st['processing_status']}"

    def test_reject_unsupported_extension(self, auth, _session):
        """An unsupported extension is rejected at upload time."""
        sid = _session
        files = {"file": ("bad.txt", b"not a video", "text/plain")}
        resp = client.post(
            "/api/videos/upload",
            files=files,
            data={"session_id": sid},
            headers=auth,
        )
        assert resp.status_code == 400
        assert "Unsupported" in resp.json()["detail"]

    def test_reject_empty_upload(self, auth, _session):
        """An empty file is rejected with a clear message."""
        sid = _session
        files = {"file": ("empty.mp4", b"", "video/mp4")}
        resp = client.post(
            "/api/videos/upload",
            files=files,
            data={"session_id": sid},
            headers=auth,
        )
        assert resp.status_code == 400

    def test_idempotent_reprocessing_no_duplicates(self, auth, _session):
        """Priority 1.2: loading a scenario into a new session must not
        duplicate frames in the original session."""
        sim = client.post(
            "/api/videos/simulate",
            json={"scenario": "normal_activity"},
            headers=auth,
        ).json()
        before = len(client.get(
            "/api/frames", params={"session_id": sim["session_id"], "limit": 100}, headers=auth
        ).json())
        # Re-load the same scenario into a NEW session — frames are scoped
        # to the new session, so the original count is unchanged.
        client.post(
            "/api/videos/simulate",
            json={"scenario": "normal_activity"},
            headers=auth,
        )
        after = len(client.get(
            "/api/frames", params={"session_id": sim["session_id"], "limit": 100}, headers=auth
        ).json())
        assert before == after, "original session frames must not be duplicated by a new scenario load"


# --------------------------------------------------------------------------
# End-to-end workflow (Priority 2)
# --------------------------------------------------------------------------


class TestEndToEndWorkflow:
    """Priority 2: full operational chain from upload through summary.

    Walks: monitoring session → upload demo clip → background frame
    extraction → provider-labelled observations → event/alert evidence →
    FTS5 searchable frames → evidence-grounded analyst follow-up →
    mission/day summary. Each step asserts the output is real and
    correctly linked, not fabricated.
    """

    @pytest.fixture(scope="class")
    def e2e_session(self, auth):
        # Stop any leftover simulation, start a clean session.
        try:
            client.post("/api/monitoring/stop", headers=auth)
        except Exception:
            pass
        resp = client.post(
            "/api/monitoring/start",
            json={"name": "e2e-workflow", "drone_id": "e2e-drone"},
            headers=auth,
        )
        assert resp.status_code == 200, resp.text
        return resp.json()["session"]["id"]

    @pytest.fixture(scope="class")
    def e2e_video(self, auth, e2e_session):
        video_file = _PROJECT_ROOT / "data" / "demo_videos" / "yard_surveillance.mp4"
        assert video_file.exists(), f"demo video missing: {video_file}"
        with open(video_file, "rb") as f:
            resp = client.post(
                "/api/videos/upload",
                files={"file": ("yard_surveillance.mp4", f, "video/mp4")},
                data={"session_id": e2e_session},
                headers=auth,
            )
        assert resp.status_code == 201, resp.text
        video_id = resp.json()["id"]
        # Process with a 1-second sample interval for enough frames.
        resp = client.post(
            f"/api/videos/{video_id}/process",
            json={"sample_interval_seconds": 1},
            headers=auth,
        )
        assert resp.status_code == 202, resp.text
        for _ in range(60):
            st = client.get(f"/api/videos/{video_id}/status", headers=auth).json()
            if st["processing_status"] in ("completed", "failed"):
                break
            time.sleep(0.5)
        assert st["processing_status"] == "completed", st
        assert st["frames_processed"] > 0
        return video_id

    def test_01_frames_extracted_and_bounded(self, auth, e2e_video, e2e_session):
        """Step 1: frame extraction is bounded and scoped to the session."""
        resp = client.get(
            "/api/frames",
            params={"video_id": e2e_video, "limit": 50},
            headers=auth,
        )
        assert resp.status_code == 200
        frames = resp.json()
        assert len(frames) > 0
        for f in frames:
            assert f["video_id"] == e2e_video
            assert f["session_id"] == e2e_session
            assert f["frame_number"] > 0
            assert f["timestamp"] is not None

    def test_02_provider_labelled_observations(self, auth, e2e_video, e2e_session):
        """Step 2: observations carry a provider label distinct from VLM.

        The heuristic provider must label frames as 'heuristic' and never
        fabricate confidence. A real VLM provider would label 'gemini'.
        """
        frames = client.get(
            "/api/frames",
            params={"video_id": e2e_video, "limit": 50},
            headers=auth,
        ).json()
        assert frames, "no frames to verify provider label"
        has_observations = False
        for f in frames:
            meta = f.get("metadata", {})
            # Provider must be labelled, not absent or fabricated.
            assert "vision_provider" in meta, f"frame {f['id']} missing vision_provider"
            provider = meta["vision_provider"]
            assert provider in ("heuristic", "gemini"), f"unknown provider: {provider}"
            if provider == "heuristic":
                # Heuristic must never claim model confidence.
                for obj in f.get("objects", []):
                    assert obj.get("confidence") is None or obj["confidence"] is None, (
                        "heuristic provider must not fabricate confidence"
                    )
            has_observations = True
        assert has_observations, "no provider label found on any frame"

    def test_03_events_and_alerts_have_evidence(self, auth, e2e_video, e2e_session):
        """Step 3: events and alerts are grounded in frame evidence."""
        events = client.get(
            "/api/events", params={"session_id": e2e_session}, headers=auth
        ).json()
        # The demo clip may or may not trigger alerts; either is valid,
        # but any alert MUST reference evidence.
        alerts = client.get(
            "/api/alerts", params={"session_id": e2e_session}, headers=auth
        ).json()
        for a in alerts:
            assert a.get("evidence"), f"alert {a['id']} missing evidence"
            assert "event_evidence" in a["evidence"]
            ev = a["evidence"]["event_evidence"]
            # event_evidence is a dict with correlation_id + frame_ids.
            assert isinstance(ev, dict), "event_evidence must be a dict"
            assert "correlation_id" in ev
            assert isinstance(ev.get("frame_ids"), list) and len(ev["frame_ids"]) > 0, (
                "alert must reference at least one frame as evidence"
            )
        # If events exist, they must link back to frames.
        for e in events:
            if "frame_id" in e:
                assert e["frame_id"], "event with frame_id must have a non-empty value"

    def test_04_frames_searchable_via_fts_and_structured(self, auth, e2e_video, e2e_session):
        """Step 4: extracted frames are searchable via FTS5 + structured."""
        # FTS search for a common term.
        search_found = False
        for term in ("vehicle", "person", "camera", "gate", "truck"):
            resp = client.get(
                "/api/frames/search",
                params={"query": term, "session_id": e2e_session, "limit": 5},
                headers=auth,
            )
            assert resp.status_code == 200
            results = resp.json()
            if results:
                search_found = True
                r = results[0]
                assert r["match_type"] in ("fts", "structured")
                assert r["frame"]["video_id"] == e2e_video
        assert search_found, "no search results for any common term"

    def test_05_analyst_followup_grounded_in_evidence(self, auth, e2e_video, e2e_session):
        """Step 5: analyst follow-up returns an evidence-grounded answer."""
        resp = client.post(
            "/api/analyst/chat",
            json={
                "session_id": e2e_session,
                "question": "What was observed in the uploaded video and were any alerts raised?",
            },
            headers=auth,
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert "answer" in data and len(data["answer"]) > 0
        # The answer must reference the session, not be a generic stub.
        assert "e2e-workflow" in data["answer"] or "alert" in data["answer"].lower() or (
            "frame" in data["answer"].lower() or "video" in data["answer"].lower()
        )

    def test_06_mission_day_summary_with_evidence(self, auth, e2e_video, e2e_session):
        """Step 6: mission/day summary reports real counts with evidence."""
        resp = client.post(
            "/api/analyst/summarize",
            json={"session_id": e2e_session},
            headers=auth,
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["session_id"] == e2e_session
        evidence = data.get("evidence", {})
        assert "frames_processed" in evidence and evidence["frames_processed"] > 0
        assert "alert_count" in evidence
        assert "event_counts" in evidence, "summary must report per-category event counts"
        # The summary text must be non-empty and not a placeholder.
        assert data.get("summary", "").strip(), "summary must not be empty"

    def test_07_frame_image_evidence_accessible(self, auth, e2e_video, e2e_session):
        """Step 7: frame image evidence is served with bounded access."""
        frames = client.get(
            "/api/frames",
            params={"video_id": e2e_video, "limit": 1},
            headers=auth,
        ).json()
        assert frames, "no frames for image access test"
        frame_id = frames[0]["id"]
        resp = client.get(f"/api/frames/{frame_id}/image", headers=auth)
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("image/")


# --------------------------------------------------------------------------
# Regression tests for the end-to-end audit fixes (Issues 1, 2, 9, 10, 11)
# --------------------------------------------------------------------------


class TestFrameSearchRegression:
    """FTS query must be authoritative and respect every structured filter."""

    @pytest.fixture(scope="class")
    def injected(self, auth):
        sim = client.post("/api/videos/simulate", json={"scenario": "normal_activity"}, headers=auth)
        assert sim.status_code == 201, sim.text
        sid = sim.json()["session_id"]
        payload = {
            "session_id": sid,
            "description": "Quartz obelisk observed beside the loading bay, person nearby, during audit regression",
            "location": "loading_bay",
            "timestamp": "2026-01-02T12:00:00Z",
        }
        resp = client.post("/api/videos/inject-frame", json=payload, headers=auth)
        assert resp.status_code == 201, resp.text
        return sid, resp.json()["frame_id"]

    def _search(self, auth, **params):
        resp = client.get("/api/frames/search", params=params, headers=auth)
        assert resp.status_code == 200, resp.text
        return resp.json()

    def test_nonmatching_query_does_not_return_structured_fallback_frames(self, auth, injected):
        sid, _ = injected
        structured = self._search(auth, session_id=sid, location="loading_bay", limit=20)
        assert structured, "structured filters should find the injected frame"
        # Issue 1: previously these structured rows leaked through as "fts" hits.
        assert self._search(
            auth, query="zzz_nonexistent_token_xyz", session_id=sid, location="loading_bay", limit=20
        ) == []

    def test_query_respects_session_location_and_object_type(self, auth, injected):
        sid, frame_id = injected
        q = "Quartz obelisk"
        hits = self._search(auth, query=q, session_id=sid, location="loading_bay", object_type="person", limit=20)
        assert frame_id in [r["frame"]["id"] for r in hits]
        assert self._search(auth, query=q, location="wrong_location", limit=20) == []
        assert self._search(auth, query=q, session_id="not-a-session", limit=20) == []
        assert self._search(auth, query=q, object_type="vehicle", limit=20) == []

    def test_iso8601_z_and_offset_time_filters(self, auth, injected):
        sid, frame_id = injected
        q = "Quartz obelisk"
        inside = self._search(
            auth, query=q, start_time="2026-01-02T11:00:00Z", end_time="2026-01-02T13:00:00Z", limit=20
        )
        assert frame_id in [r["frame"]["id"] for r in inside]
        # 17:30 IST == 12:00 UTC, so an IST offset must be normalized to UTC.
        assert self._search(auth, query=q, start_time="2026-01-02T17:30:00+05:30", limit=20)
        assert self._search(auth, query=q, end_time="2026-01-02T11:00:00Z", limit=20) == []
        assert self._search(auth, query=q, start_time="2026-01-03T00:00:00Z", limit=20) == []

    def test_fts_query_punctuation_is_sanitized(self, auth, injected):
        sid, _ = injected
        for q in ('Quartz "obelisk" OR', "Quartz* AND (", "obelisk; DROP TABLE frames;", "!!! ???"):
            assert isinstance(self._search(auth, query=q, session_id=sid, limit=10), list)

    def test_parse_dt_normalizes_aware_timestamps(self):
        from app.agent.tools import _parse_dt

        assert _parse_dt("2026-01-02T12:00:00Z") == datetime(2026, 1, 2, 12, 0, 0)
        assert _parse_dt("2026-01-02T17:30:00+05:30") == datetime(2026, 1, 2, 12, 0, 0)
        assert _parse_dt("2026-01-02 12:00:00") == datetime(2026, 1, 2, 12, 0, 0)
        assert _parse_dt("not-a-date") is None
        assert _parse_dt(None) is None


class TestRateLimitIsolation:
    def test_login_limit_is_per_ip_and_email_with_retry_after(self):
        from app.core.rate_limit import reset_rate_limits

        reset_rate_limits()
        ip_headers = {"X-Forwarded-For": "198.51.100.77"}
        for _ in range(10):
            resp = client.post(
                "/api/auth/login",
                json={"email": "rate-account-a@example.com", "password": "wrong-pass-1"},
                headers=ip_headers,
            )
            assert resp.status_code == 401, resp.text
        blocked = client.post(
            "/api/auth/login",
            json={"email": "rate-account-a@example.com", "password": "wrong-pass-1"},
            headers=ip_headers,
        )
        assert blocked.status_code == 429, blocked.text
        assert blocked.headers.get("retry-after") == "300"
        # Issue 9: a different email behind the SAME proxy IP must not be locked out.
        other = client.post(
            "/api/auth/login",
            json={"email": "rate-account-b@example.com", "password": "wrong-pass-1"},
            headers=ip_headers,
        )
        assert other.status_code == 401, other.text
        reset_rate_limits()


class TestStaleSessionReconciliation:
    def test_running_session_is_closed_as_stopped(self, auth):
        from app.database.db import SessionLocal
        from app.database.models import MonitoringSession
        from app.main import _reconcile_stale_sessions

        resp = client.post("/api/monitoring/start", json={"name": "reconcile-regression"}, headers=auth)
        assert resp.status_code == 200, resp.text
        sid = resp.json()["session"]["id"]
        with SessionLocal() as db:
            s = db.get(MonitoringSession, sid)
            assert s is not None
            s.status = "running"
            db.commit()
        _reconcile_stale_sessions()
        with SessionLocal() as db:
            assert db.get(MonitoringSession, sid).status == "stopped"
        status = client.get("/api/monitoring/status", headers=auth)
        assert status.status_code == 200
        # Controls must remain usable (Issue 2).
        restart = client.post("/api/monitoring/start", json={"name": "post-reconcile"}, headers=auth)
        assert restart.status_code == 200, restart.text
        client.post("/api/monitoring/stop", headers=auth)
