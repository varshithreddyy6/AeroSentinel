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

import argparse
import json
import math
import os
import platform
import sqlite3
import statistics
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path


_PROJECT_ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_PROJECT_ROOT / 'data' / 'database' / 'scalability.db'}")

sys_path = str(_PROJECT_ROOT / "backend")
import sys

sys.path.insert(0, sys_path)

from sqlalchemy import text  # noqa: E402

from app.database.db import Base, engine, SessionLocal  # noqa: E402
from app.database.init_db import init_db  # noqa: E402
from app.database.models import DetectedObject, Frame, MonitoringSession, User, Video  # noqa: E402

SCALES = [1000, 5000, 10000, 25000]
SEARCH_TERMS = ["vehicle", "person", "gate", "truck", "perimeter"]
REPEATS = 5
BENCH_USER_ID = "bench-user-0001"


def _fresh_db() -> None:
    # Clear only the configured experiment database. Resolve SQLAlchemy's
    # database component rather than appending suffixes to the URL string.
    if engine.url.get_backend_name() == "sqlite":
        database = engine.url.database
        if database and database != ":memory:":
            database_path = Path(database).expanduser().resolve()
            for suffix in ("", "-wal", "-shm"):
                target = Path(f"{database_path}{suffix}")
                if target.exists():
                    target.unlink()
    Base.metadata.drop_all(bind=engine)
    init_db()


def _seed_data(target_frames: int) -> tuple[str, str]:
    """Insert `target_frames` frames with realistic content so FTS has
    meaningful text to index. Returns (session_id, video_id)."""
    session_id = uuid.uuid4().hex
    video_id = uuid.uuid4().hex
    db = SessionLocal()
    try:
        # C1 fix: monitoring_sessions.user_id is NOT NULL. Seed a bench user.
        user = db.get(User, BENCH_USER_ID)
        if user is None:
            from app.core.security import hash_password
            pw_hash, salt = hash_password(uuid.uuid4().hex)
            user = User(
                id=BENCH_USER_ID,
                email=f"bench-{uuid.uuid4().hex}@example.com",
                password_hash=pw_hash,
                salt=salt,
            )
            db.add(user)
            db.commit()
        bench_now = datetime.now(timezone.utc).replace(tzinfo=None)
        session = MonitoringSession(
            id=session_id,
            user_id=BENCH_USER_ID,
            name=f"scalability-{target_frames}",
            drone_id="DRN-BENCH",
            status="stopped",
            start_time=bench_now,
        )
        db.add(session)
        db.add(Video(id=video_id, session_id=session_id, filename="bench.mp4", storage_path=""))
        db.commit()

        base_time = bench_now - timedelta(seconds=target_frames)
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


def _assert_frame_count(db, expected: int, workload: str) -> None:
    actual = db.execute(text("SELECT count(*) FROM frames")).scalar_one()
    if actual != expected:
        raise RuntimeError(
            f"{workload} scale mismatch: expected {expected:,} frames, found {actual:,}"
        )


def bench_search(frames: int) -> dict:
    """Measure FTS5 search latency after verifying the current database scale."""
    db = SessionLocal()
    try:
        _assert_frame_count(db, frames, "FTS5 search")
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
            # Nearest-rank percentile (the 24th observation for 25 measurements).
            "p95_ms": round(sorted(latencies)[math.ceil(0.95 * len(latencies)) - 1], 3),
            "max_ms": round(max(latencies), 3),
            "samples_ms": [round(value, 6) for value in latencies],
        }
    finally:
        db.close()


def bench_dashboard(frames: int) -> dict:
    """Measure dashboard summary latency after verifying the current scale."""
    db = SessionLocal()
    try:
        _assert_frame_count(db, frames, "dashboard")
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
            "samples_ms": [round(value, 6) for value in latencies],
        }
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local SQLite/FTS5 scalability experiment.")
    parser.add_argument(
        "--output",
        type=Path,
        default=_PROJECT_ROOT / "reports" / "scalability_results.txt",
        help="where to write this run's results (defaults to reports/scalability_results.txt)",
    )
    parser.add_argument(
        "--raw-output",
        type=Path,
        default=_PROJECT_ROOT / "reports" / "scalability_raw_samples.json",
        help="where to write per-query raw timing samples as JSON",
    )
    args = parser.parse_args()
    output_path = args.output if args.output.is_absolute() else _PROJECT_ROOT / args.output
    raw_output_path = args.raw_output if args.raw_output.is_absolute() else _PROJECT_ROOT / args.raw_output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    raw_output_path.parent.mkdir(parents=True, exist_ok=True)

    print("=" * 78)
    print("DRONE SECURITY ANALYST - SCALABILITY EXPERIMENT")
    print("=" * 78)
    print("Database: SQLite (WAL) + FTS5. Measurements are local and single-machine.")
    print(f"Platform: {platform.platform()} | Python {platform.python_version()} | SQLite {sqlite3.sqlite_version}")
    print()

    insert_rows = []
    search_rows = []
    dash_rows = []
    # Keep each scale's seeded database in place while its reads are timed.
    # Previously all four databases were seeded first, so every search and
    # dashboard measurement actually queried only the final 25k-frame database.
    for n in SCALES:
        insert_result = bench_insert(n)  # resets and seeds exactly n frames
        insert_rows.append(insert_result)
        print(
            f"[insert] {n:>6} frames: {insert_result['elapsed_s']:.3f}s  "
            f"({insert_result['fps']:.1f} frames/s)"
        )

        search_result = bench_search(n)
        search_rows.append(search_result)
        print(
            f"[search] {n:>6} frames: p50 {search_result['p50_ms']:.2f}ms  "
            f"p95 {search_result['p95_ms']:.2f}ms  max {search_result['max_ms']:.2f}ms "
            f"({search_result['searches']} searches; scale verified)"
        )

        dashboard_result = bench_dashboard(n)
        dash_rows.append(dashboard_result)
        print(
            f"[dash  ] {n:>6} frames: p50 {dashboard_result['p50_ms']:.2f}ms  "
            f"max {dashboard_result['max_ms']:.2f}ms (scale verified)"
        )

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
    out = output_path
    with open(out, "w", encoding="utf-8") as f:
        f.write("DRONE SECURITY ANALYST - SCALABILITY EXPERIMENT RESULTS\n")
        f.write("=" * 78 + "\n")
        f.write("Database: SQLite (WAL) + FTS5. Local single-machine measurements; not a production capacity claim.\n")
        f.write("Scale validation: each search/dashboard run checked the exact frames-table row count before timing.\n")
        f.write("p95: nearest-rank percentile over 25 searches (five terms × five repetitions).\n")
        f.write(f"Platform: {platform.platform()} | Python {platform.python_version()} | SQLite {sqlite3.sqlite_version}\n\n")
        for r in insert_rows:
            f.write(f"insert {r['frames']} frames: {r['elapsed_s']}s ({r['fps']} fps)\n")
        for r in search_rows:
            f.write(
                f"search {r['frames']} frames: p50 {r['p50_ms']}ms p95 {r['p95_ms']}ms max {r['max_ms']}ms\n"
            )
        for r in dash_rows:
            f.write(f"dashboard {r['frames']} frames: p50 {r['p50_ms']}ms max {r['max_ms']}ms\n")
    print(f"\nResults saved to {out}")

    raw_payload = {
        "run_utc": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "sqlite": sqlite3.sqlite_version,
        },
        "methodology": {
            "database": "SQLite WAL with the application's FTS5 triggers",
            "scales_frames": SCALES,
            "search_terms": SEARCH_TERMS,
            "search_repetitions_per_term": REPEATS,
            "search_samples_per_scale": len(SEARCH_TERMS) * REPEATS,
            "dashboard_samples_per_scale": REPEATS,
            "percentile": "nearest rank; ceil(0.95 * n), 24th sorted sample for n=25",
            "scale_guard": "exact frames table count checked before every read workload",
        },
        "insert_results": insert_rows,
        "search_results": search_rows,
        "dashboard_results": dash_rows,
    }
    with open(raw_output_path, "w", encoding="utf-8") as raw_file:
        json.dump(raw_payload, raw_file, indent=2)
        raw_file.write("\n")
    print(f"Raw timing samples saved to {raw_output_path}")


if __name__ == "__main__":
    main()
