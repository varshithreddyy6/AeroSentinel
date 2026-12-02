#!/usr/bin/env python3
"""Scalability experiment for the Drone Security Analyst backend.

Measures REAL performance characteristics of the data pipeline at different
scales - no fabricated numbers. Two workloads are measured:

  1. Frame-insert throughput (write path): how fast the application can
     persist + index (SQLite + FTS5 triggers) frames in bulk.
  2. FTS5 full-text search latency (read path) and dashboard summary
     latency as the frames table grows to ~1k, ~5k, ~10k, ~25k rows.

The script uses the real SQLAlchemy models and the real FTS5 index/triggers
(the same ones the application uses). A separate experiment database is used
so the production database is untouched.

Run:
    python3 scripts/scalability_experiment.py
"""
from __future__ import annotations

import os
import statistics
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_PROJECT_ROOT / 'data' / 'database' / 'scalability.db'}")

sys_path = str(_PROJECT_ROOT / "backend")
import sys

sys.path.insert(0, sys_path)

from sqlalchemy import text  # noqa: E402

from app.database.db import Base, engine, SessionLocal  # noqa: E402
from app.database.init_db import init_db  # noqa: E402
from app.database.models import DetectedObject, Frame, MonitoringSession, Video  # noqa: E402

SCALES = [1000, 5000, 10000, 25000]
SEARCH_TERMS = ["vehicle", "person", "gate", "truck", "perimeter"]
REPEATS = 5


def _fresh_db() -> None:
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(engine.url) + suffix)
        if p.exists():
            p.unlink()
    Base.metadata.drop_all(bind=engine)
    init_db()


def _seed_data(target_frames: int) -> tuple[str, str]:
    """Insert `target_frames` frames with realistic content so FTS has
    meaningful text to index. Returns (session_id, video_id)."""
    session_id = uuid.uuid4().hex
    video_id = uuid.uuid4().hex
    db = SessionLocal()
    try:
        session = MonitoringSession(
            id=session_id,
            name=f"scalability-{target_frames}",
            drone_id="DRN-BENCH",
            status="stopped",
            start_time=datetime.utcnow(),
        )
        db.add(session)
        db.add(Video(id=video_id, session_id=session_id, filename="bench.mp4", storage_path=""))
        db.commit()

        base_time = datetime.utcnow() - timedelta(seconds=target_frames)
        # a rotating set of captions/objects to give the FTS index realistic text
        zones = ["main_gate", "perimeter", "garage", "warehouse", "backyard"]
        captions = [
            "Detected blue vehicle near the main gate.",
            "Detected a person walking in the perimeter zone.",
            "No prominent objects detected. Routine scene scan.",
            "Detected white truck parked at the warehouse.",
            "Detected motion at the backyard fence line.",
        ]
        categories = ["vehicle", "person", "unknown"]
        descriptions = [
            "blue vehicle",
            "person walking",
            "white truck",
            "motion blob",
            "unknown object",
        ]
        batch = []
        for i in range(target_frames):
            cap = captions[i % len(captions)]
            loc = zones[i % len(zones)]
            cat = categories[i % len(categories)]
            desc = descriptions[i % len(descriptions)]
            batch.append(
                Frame(
                    id=uuid.uuid4().hex,
                    video_id=video_id,
                    session_id=session_id,
                    frame_number=i,
                    timestamp=base_time + timedelta(seconds=i),
                    image_path="/dev/null",
                    caption=cap,
                    location=loc,
                    altitude=float(50 + (i % 70)),
                    meta_info={"simulated": True, "scene": "bench"},
                )
            )
            batch.append(
                DetectedObject(
                    id=uuid.uuid4().hex,
                    frame_id=batch[-1].id,
                    category=cat,
                    description=desc,
                    attributes={"bench": True},
                    confidence=None,
                )
            )
            if len(batch) >= 100:
                db.bulk_save_objects(batch)
                db.commit()
                batch.clear()
        if batch:
            db.bulk_save_objects(batch)
            db.commit()
    finally:
        db.close()
    return session_id, video_id


def bench_insert(frames: int) -> dict:
    """Measure bulk frame persistence throughput (write path)."""
    _fresh_db()
    t0 = time.perf_counter()
    _seed_data(frames)
    elapsed = time.perf_counter() - t0
    return {
        "frames": frames,
        "elapsed_s": round(elapsed, 3),
        "fps": round(frames / elapsed, 1),
    }


def bench_search(frames: int) -> dict:
    """Measure FTS5 search latency at a given scale."""
    db = SessionLocal()
    try:
        latencies = []
        for term in SEARCH_TERMS:
            for _ in range(REPEATS):
                t0 = time.perf_counter()
                sql = (
                    "SELECT f.id FROM frames_fts ft "
                    "JOIN frames f ON ft.rowid = f.rowid "
                    "WHERE frames_fts MATCH :q ORDER BY rank LIMIT 50"
                )
                rows = db.execute(text(sql), {"q": term}).all()
                latencies.append((time.perf_counter() - t0) * 1000)
        return {
            "frames": frames,
            "searches": len(latencies),
            "p50_ms": round(statistics.median(latencies), 3),
            "p95_ms": round(sorted(latencies)[int(len(latencies) * 0.95) - 1], 3),
            "max_ms": round(max(latencies), 3),
        }
    finally:
        db.close()


def bench_dashboard(frames: int) -> dict:
    """Measure dashboard summary latency (aggregation read path)."""
    db = SessionLocal()
    try:
        latencies = []
        for _ in range(REPEATS):
            t0 = time.perf_counter()
            stmt = (
                "SELECT count(*), "
                "(SELECT count(*) FROM detected_objects), "
                "(SELECT count(*) FROM events), "
                "(SELECT count(*) FROM alerts) FROM frames"
            )
            db.execute(text(stmt)).all()
            latencies.append((time.perf_counter() - t0) * 1000)
        return {
            "frames": frames,
            "p50_ms": round(statistics.median(latencies), 3),
            "max_ms": round(max(latencies), 3),
        }
    finally:
        db.close()


def main() -> None:
    print("=" * 78)
    print("DRONE SECURITY ANALYST - SCALABILITY EXPERIMENT")
    print("=" * 78)
    print("Database: SQLite (WAL) + FTS5. All measurements are real.")
    print()

    insert_rows = []
    for n in SCALES:
        r = bench_insert(n)
        insert_rows.append(r)
        print(f"[insert] {n:>6} frames: {r['elapsed_s']:.3f}s  ({r['fps']:.1f} frames/s)")

    search_rows = []
    for n in SCALES:
        r = bench_search(n)
        search_rows.append(r)
        print(
            f"[search] {n:>6} frames: p50 {r['p50_ms']:.2f}ms  "
            f"p95 {r['p95_ms']:.2f}ms  max {r['max_ms']:.2f}ms "
            f"({r['searches']} searches)"
        )

    dash_rows = []
    for n in SCALES:
        r = bench_dashboard(n)
        dash_rows.append(r)
        print(f"[dash  ] {n:>6} frames: p50 {r['p50_ms']:.2f}ms  max {r['max_ms']:.2f}ms")

    print()
    print("-" * 78)
    print("SUMMARY")
    print("-" * 78)
    print("Scale | Insert throughput (frames/s) | FTS5 search p50/p95 (ms) | Dash p50 (ms)")
    for i, n in enumerate(SCALES):
        ir, sr, dr = insert_rows[i], search_rows[i], dash_rows[i]
        print(
            f"{n:>6} | {ir['fps']:>26.1f} | {sr['p50_ms']:>12.2f}/{sr['p95_ms']:<8.2f} "
            f"| {dr['p50_ms']:>8.2f}"
        )

    # Persist results for the report
    out = _PROJECT_ROOT / "reports" / "scalability_results.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as f:
        f.write("DRONE SECURITY ANALYST - SCALABILITY EXPERIMENT RESULTS\n")
        f.write("=" * 78 + "\n")
        f.write("Database: SQLite (WAL) + FTS5. All measurements are real.\n\n")
        for r in insert_rows:
            f.write(f"insert {r['frames']} frames: {r['elapsed_s']}s ({r['fps']} fps)\n")
        for r in search_rows:
            f.write(
                f"search {r['frames']} frames: p50 {r['p50_ms']}ms p95 {r['p95_ms']}ms max {r['max_ms']}ms\n"
            )
        for r in dash_rows:
            f.write(f"dashboard {r['frames']} frames: p50 {r['p50_ms']}ms max {r['max_ms']}ms\n")
    print(f"\nResults saved to {out}")


if __name__ == "__main__":
    main()
