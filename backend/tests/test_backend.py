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
    payload = {"email": "pytest@flytbase.dev", "password": "pytest-pass-1"}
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
        assert resp.json()["email"] == "pytest@flytbase.dev"

    def test_duplicate_registration_conflicts(self):
        resp = client.post(
            "/api/auth/register",
            json={"email": "pytest@flytbase.dev", "password": "another-pass"},
        )
        assert resp.status_code == 409

    def test_login_success(self):
        resp = client.post(
            "/api/auth/login",
            json={"email": "pytest@flytbase.dev", "password": "pytest-pass-1"},
        )
        assert resp.status_code == 200
        assert resp.json()["access_token"]

    def test_login_wrong_password(self):
        resp = client.post(
            "/api/auth/login",
            json={"email": "pytest@flytbase.dev", "password": "wrong-password"},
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
        resp = client.post(
            f"/api/videos/{vid}/process",
            json={"sample_interval_seconds": 2},
            headers=auth,
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["frames_processed"] > 0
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
            # Every alert must reference evidence: observations + rule
            assert a["evidence"], f"alert {a['id']} has no evidence"
            assert "event_evidence" in a["evidence"]

    def test_alert_acknowledge(self, auth, loitering_session):
        alerts = client.get("/api/alerts", params={"session_id": loitering_session}, headers=auth).json()
        alert_id = alerts[0]["id"]
        resp = client.post(f"/api/alerts/{alert_id}/acknowledge", headers=auth)
        assert resp.status_code == 200
        after = client.get("/api/alerts", params={"session_id": loitering_session}, headers=auth).json()
        target = next(a for a in after if a["id"] == alert_id)
        assert target["acknowledged"] is True


# --------------------------------------------------------------------------
# AI analyst
# --------------------------------------------------------------------------


class TestAnalyst:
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
            user = db.query(User).filter(User.email == "pytest@flytbase.dev").first()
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
