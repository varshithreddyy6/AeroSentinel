"""End-to-end smoke test of the backend API (in-process TestClient).

Exercises the complete flow: auth -> monitoring -> telemetry -> scenarios ->
video upload/processing -> frame indexing -> search -> events -> alerts ->
analyst Q&A -> dashboard. Run: python scripts/smoke_test.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from uuid import uuid4

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

from app.database.init_db import init_db  # noqa: E402
from app.main import app  # noqa: E402

PASS = 0
FAIL = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name} {detail}")


def main() -> int:
    init_db()
    client = TestClient(app)
    print("== 1. Health ==")
    r = client.get("/api/health")
    check("health endpoint", r.status_code == 200, str(r.status_code))

    print("== 2. Auth ==")
    email = f"smoke-{uuid4().hex}@example.com"
    password = f"Smoke-{uuid4().hex}-9a"
    r = client.post("/api/auth/register", json={"email": email, "password": password})
    check("register unique test account", r.status_code == 201, r.text[:120])
    if r.status_code != 201:
        return 1
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    check("login", r.status_code == 200, r.text[:120])
    token = r.json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}
    r = client.get("/api/auth/me", headers=auth)
    check("me endpoint", r.status_code == 200 and r.json()["email"] == email)
    r = client.get("/api/dashboard/summary")
    check("protected route requires auth", r.status_code == 401)

    print("== 3. Monitoring simulation ==")
    r = client.post("/api/monitoring/start", json={"name": "Smoke test session", "drone_id": "DRN-SIM-001"}, headers=auth)
    check("start monitoring", r.status_code == 200, r.text[:120])
    session_id = r.json()["session"]["id"]
    time.sleep(4)
    r = client.get("/api/monitoring/status", headers=auth)
    st = r.json()
    check("telemetry streaming", st["latest_telemetry"] is not None, str(st))
    check("telemetry labelled simulated", st["latest_telemetry"]["is_simulated"] is True)
    check("simulation label present", "SIMULATED" in st["simulation_label"])
    r = client.post("/api/monitoring/pause", headers=auth)
    check("pause monitoring", r.status_code == 200)
    r = client.post("/api/monitoring/resume", headers=auth)
    check("resume monitoring", r.status_code == 200)
    client.post("/api/monitoring/stop", headers=auth)

    print("== 4. Simulated scenarios ==")
    r = client.post("/api/videos/simulate", json={"scenario": "repeated_vehicle"}, headers=auth)
    check("simulate repeated_vehicle", r.status_code == 201, r.text[:120])
    repeated_session = r.json()["session_id"]

    r = client.post("/api/videos/simulate", json={"scenario": "midnight_loitering"}, headers=auth)
    check("simulate midnight_loitering", r.status_code == 201)

    r = client.post("/api/videos/simulate", json={"scenario": "restricted_zone"}, headers=auth)
    check("simulate restricted_zone", r.status_code == 201)

    r = client.post("/api/videos/simulate", json={"scenario": "drone_safety"}, headers=auth)
    check("simulate drone_safety", r.status_code == 201)

    r = client.post("/api/videos/simulate", json={"scenario": "normal_activity"}, headers=auth)
    check("simulate normal_activity", r.status_code == 201)
    normal_session = r.json()["session_id"]

    print("== 5. Events & alerts ==")
    r = client.get("/api/events", params={"session_id": repeated_session}, headers=auth)
    events = r.json()
    cats = [e["category"] for e in events]
    check("repeated vehicle event created", "repeated_vehicle_entry" in cats, str(cats))
    check("event labelled probable", any("probable" in e["description"].lower() for e in events))

    r = client.get("/api/alerts", params={"session_id": repeated_session}, headers=auth)
    check("repeated-entry alert generated", len(r.json()) >= 1)

    r = client.get("/api/alerts", headers=auth)
    all_alerts = r.json()
    check("alerts exist across scenarios", len(all_alerts) >= 4, f"count={len(all_alerts)}")
    categories = {a["category"] for a in all_alerts}
    check("loitering alert present", "loitering" in categories, str(categories))
    check("restricted-zone alert present", "restricted_zone_entry" in categories, str(categories))
    check("drone safety alert present", "drone_safety" in categories, str(categories))

    alert_id = all_alerts[0]["id"]
    r = client.post(f"/api/alerts/{alert_id}/acknowledge", headers=auth)
    check("acknowledge alert", r.status_code == 200 and r.json()["acknowledged"] is True)

    r = client.get("/api/alerts", params={"session_id": normal_session}, headers=auth)
    normal_alerts = r.json()
    # F-03 fix: normal_activity is anchored to a fixed daytime local time
    # (10:00 property local), deterministically outside the 22:00-06:00
    # high-risk window, so it must produce zero alerts of any kind.
    check("normal activity produces no alerts", len(normal_alerts) == 0, str(normal_alerts))

    print("== 6. Video upload & processing ==")
    video_path = PROJECT_ROOT / "data" / "demo_videos" / "yard_surveillance.mp4"
    if not video_path.exists():
        print("  (skip: demo video missing - run scripts/generate_demo_data.py)")
    else:
        with open(video_path, "rb") as fh:
            r = client.post(
                "/api/videos/upload",
                files={"file": ("yard_surveillance.mp4", fh, "video/mp4")},
                data={"session_id": session_id},
                headers=auth,
            )
        check("video upload", r.status_code == 201, r.text[:150])
        video_id = r.json()["id"]
        r = client.post(f"/api/videos/{video_id}/process", json={"sample_interval_seconds": 4.0}, headers=auth)
        # H6: processing is backgrounded -> 202 Accepted. TestClient runs the
        # background task to completion before returning, so status is ready.
        check("video processing started", r.status_code == 202, r.text[:150])
        r = client.get(f"/api/videos/{video_id}/status", headers=auth)
        check("video processing", r.json().get("frames_processed", 0) > 0, r.text[:150])
        check("video completed", r.json()["processing_status"] == "completed", r.text[:150])

    print("== 7. Frame indexing & search ==")
    r = client.get("/api/frames", params={"session_id": session_id}, headers=auth)
    frames = r.json()
    check("frames indexed", len(frames) > 0, f"count={len(frames)}")
    if frames:
        f = frames[0]
        check("frame has caption", len(f.get("caption", "")) > 0)
        check("frame has metadata", "metadata" in f and isinstance(f["metadata"], dict))
        check("frame has timestamp", f.get("timestamp"))
        r2 = client.get(f"/api/frames/{f['id']}/image", headers=auth)
        check("frame image served", r2.status_code == 200)

    r = client.get("/api/frames/search", params={"query": "vehicle"}, headers=auth)
    check("FTS search 'vehicle'", r.status_code == 200, r.text[:120])
    r = client.get("/api/frames/search", params={"object_type": "vehicle"}, headers=auth)
    check("structured search by object_type=vehicle", r.status_code == 200)
    r = client.get("/api/frames/search", params={"location": "main_gate"}, headers=auth)
    check("structured search by location", r.status_code == 200 and len(r.json()) > 0)
    r = client.get("/api/frames/search", params={"object_description": "blue pickup truck"}, headers=auth)
    check("search by object description", r.status_code == 200 and len(r.json()) >= 2, r.text[:120])

    print("== 8. AI analyst ==")
    questions = [
        "What objects were detected?",
        "How many vehicle observations were recorded?",
        "Was anyone detected near the main gate?",
        "Which security alerts were generated?",
        "Show the frames associated with the blue pickup truck.",
        "Were there any drone safety concerns?",
        "Summarize the monitoring session.",
    ]
    for q in questions:
        r = client.post("/api/analyst/chat", json={"question": q, "session_id": session_id}, headers=auth)
        check(f"analyst Q: {q[:45]}", r.status_code == 200 and len(r.json()["answer"]) > 0, r.text[:120])
    r = client.post("/api/analyst/chat", json={"question": "How many elephants were seen?"}, headers=auth)
    ans = r.json()["answer"]
    check("analyst admits missing evidence", "no" in ans.lower() or "not" in ans.lower() or "sufficient" in ans.lower(), ans[:150])

    r = client.get("/api/analyst/conversations", headers=auth)
    check("conversations listed", r.status_code == 200 and len(r.json()) > 0)
    conv_id = r.json()[0]["id"]
    r = client.get(f"/api/analyst/conversations/{conv_id}", headers=auth)
    check("conversation detail", r.status_code == 200 and len(r.json()["messages"]) >= 2)

    print("== 9. Dashboard ==")
    r = client.get("/api/dashboard/summary", headers=auth)
    s = r.json()
    check("dashboard summary", r.status_code == 200 and s["total_frames"] > 0 and s["total_alerts"] > 0, str(s)[:150])

    print(f"\nRESULT: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
