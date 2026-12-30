#!/usr/bin/env python3
"""Reproducible vision-provider evaluation (Priority 4.4).

Builds a small labelled test set of synthetic frames, runs the configured
vision provider on each, and compares detected objects against ground-truth
annotations. Reports precision / recall / F1, false positives / negatives,
per-class results, latency, and hardware — with honest limitations.

This evaluates the HEURISTIC provider (real OpenCV image inference). It does
NOT claim semantic VLM capability. If a Gemini API key is configured, the
same harness can evaluate the VLM provider; no results are invented.

Usage:
    cd backend
    python ../scripts/evaluate_vision.py
    # or with a different provider:
    VISION_PROVIDER=gemini GEMINI_API_KEY=... python ../scripts/evaluate_vision.py

The script writes raw results to reports/evaluation_results.txt and prints a
summary table to stdout.
"""
from __future__ import annotations

import os
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

# Ensure the backend package is importable.
_BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(_BACKEND))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.services.vision_analyzer import get_vision_analyzer  # noqa: E402

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "reports"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Labelled test set (synthetic, deterministic)
# ---------------------------------------------------------------------------
# Each case defines a scene to render and the ground-truth objects expected.
# Objects are matched by category. The heuristic provider detects colour
# blobs for vehicles and skin-tone blobs for persons.
TEST_SET = [
    {
        "name": "empty_scene",
        "ground_truth": [],
        "description": "Empty yard, no objects.",
    },
    {
        "name": "person_present",
        "ground_truth": [{"category": "person"}],
        "description": "A person standing in the frame.",
    },
    {
        "name": "vehicle_blue",
        "ground_truth": [{"category": "vehicle"}],
        "description": "A blue vehicle in the frame.",
    },
    {
        "name": "vehicle_red",
        "ground_truth": [{"category": "vehicle"}],
        "description": "A red vehicle in the frame.",
    },
    {
        "name": "person_and_vehicle",
        "ground_truth": [{"category": "person"}, {"category": "vehicle"}],
        "description": "A person and a vehicle both present.",
    },
    {
        "name": "empty_scene_2",
        "ground_truth": [],
        "description": "Another empty scene (no-object control).",
    },
]


def _render_scene(name: str, objects: list[str]) -> np.ndarray:
    """Render a synthetic test frame with the given objects.

    Objects are drawn as filled rectangles in recognizable colours:
    - person: skin-tone ellipse
    - vehicle: coloured rectangle (blue or red)
    """
    img = np.full((480, 640, 3), 30, dtype=np.uint8)
    # Gradient sky.
    sky = np.linspace(25, 60, 480, dtype=np.uint8)
    img[:, :, 1] = sky[:, None]
    # Ground.
    img[320:, :, 0] = 80
    img[320:, :, 2] = 70

    for obj in objects:
        if obj == "person":
            # Skin-tone ellipse (tall, narrow).
            cv2.ellipse(img, (320, 280), (25, 60), 0, 0, 360, (80, 160, 220), -1)
            cv2.ellipse(img, (320, 230), (18, 22), 0, 0, 360, (80, 160, 220), -1)
        elif obj == "vehicle_blue":
            cv2.rectangle(img, (200, 300), (440, 360), (200, 60, 60), -1)  # BGR blue
        elif obj == "vehicle_red":
            cv2.rectangle(img, (200, 300), (440, 360), (60, 60, 220), -1)  # BGR red
    cv2.putText(img, name.upper(), (40, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (200, 200, 200), 2)
    return img


def _objects_for_scene(name: str) -> list[str]:
    if name == "person_present":
        return ["person"]
    if name == "vehicle_blue":
        return ["vehicle_blue"]
    if name == "vehicle_red":
        return ["vehicle_red"]
    if name == "person_and_vehicle":
        return ["person", "vehicle_blue"]
    return []


def _match_categories(detected: list[dict], ground_truth: list[dict]) -> tuple[int, int, int]:
    """Return (tp, fp, fn) by category matching."""
    det_cats = {o.get("category") for o in detected}
    gt_cats = {o.get("category") for o in ground_truth}
    tp = len(det_cats & gt_cats)
    fp = len(det_cats - gt_cats)
    fn = len(gt_cats - det_cats)
    return tp, fp, fn


def main() -> int:
    provider_name = os.getenv("VISION_PROVIDER", settings.vision_provider)
    analyzer = get_vision_analyzer(provider_name)

    lines: list[str] = []
    lines.append("=" * 70)
    lines.append("AeroSentinel Vision Provider Evaluation")
    lines.append(f"Timestamp: {datetime.now().isoformat()}")
    lines.append(f"Provider: {provider_name}")
    lines.append(f"Model/Provider class: {type(analyzer).__name__}")
    lines.append(f"Python: {sys.version.split()[0]}")
    lines.append(f"OpenCV: {cv2.__version__}")
    lines.append(f"numpy: {np.__version__}")
    lines.append("=" * 70)
    lines.append("")
    lines.append("NOTE: This evaluates the heuristic OpenCV provider (real image")
    lines.append("inference, NOT a semantic VLM). Confidence scores are not")
    lines.append("invented — the heuristic provider reports None when unavailable.")
    lines.append("")

    tmp_dir = OUTPUT_DIR / "eval_frames"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    total_tp = total_fp = total_fn = 0
    per_class: dict[str, dict[str, int]] = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    latencies: list[float] = []

    lines.append(f"{'Case':<22} {'GT':<12} {'Detected':<20} {'TP':>3} {'FP':>3} {'FN':>3} {'Latency(ms)':>12}")
    lines.append("-" * 90)

    for case in TEST_SET:
        objects_to_draw = _objects_for_scene(case["name"])
        img = _render_scene(case["name"], objects_to_draw)
        img_path = tmp_dir / f"{case['name']}.jpg"
        cv2.imwrite(str(img_path), img)

        t0 = time.perf_counter()
        try:
            result = analyzer.analyze(img_path)
            detected = result.objects
            error = None
        except Exception as exc:
            detected = []
            error = str(exc)[:100]
        elapsed_ms = (time.perf_counter() - t0) * 1000
        latencies.append(elapsed_ms)

        tp, fp, fn = _match_categories(detected, case["ground_truth"])
        total_tp += tp
        total_fp += fp
        total_fn += fn
        for o in detected:
            per_class[o.get("category", "unknown")]["tp" if o.get("category") in {g["category"] for g in case["ground_truth"]} else "fp"] += 1
        for g in case["ground_truth"]:
            if g["category"] not in {o.get("category") for o in detected}:
                per_class[g["category"]]["fn"] += 1

        gt_str = ",".join(sorted({g["category"] for g in case["ground_truth"]})) or "(none)"
        det_str = ",".join(sorted({o.get("category", "?") for o in detected})) or "(none)"
        status = "" if error is None else f" [ERROR: {error}]"
        lines.append(f"{case['name']:<22} {gt_str:<12} {det_str:<20} {tp:>3} {fp:>3} {fn:>3} {elapsed_ms:>10.1f}ms{status}")

    # Aggregate metrics.
    precision = total_tp / (total_tp + total_fp) if (total_tp + total_fp) else 0.0
    recall = total_tp / (total_tp + total_fn) if (total_tp + total_fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0

    lines.append("-" * 90)
    lines.append("")
    lines.append("AGGREGATE RESULTS (category-level, exact category match)")
    lines.append(f"  True positives:  {total_tp}")
    lines.append(f"  False positives: {total_fp}")
    lines.append(f"  False negatives: {total_fn}")
    lines.append(f"  Precision:       {precision:.3f}")
    lines.append(f"  Recall:          {recall:.3f}")
    lines.append(f"  F1 score:        {f1:.3f}")
    lines.append(f"  Mean latency:    {sum(latencies)/len(latencies):.1f} ms/frame")
    lines.append(f"  Max latency:     {max(latencies):.1f} ms/frame")
    lines.append(f"  Min latency:     {min(latencies):.1f} ms/frame")
    lines.append("")
    lines.append("PER-CLASS BREAKDOWN")
    for cls, counts in sorted(per_class.items()):
        c_tp = counts["tp"]
        c_fp = counts.get("fp", 0)
        c_fn = counts.get("fn", 0)
        c_p = c_tp / (c_tp + c_fp) if (c_tp + c_fp) else 0.0
        c_r = c_tp / (c_tp + c_fn) if (c_tp + c_fn) else 0.0
        lines.append(f"  {cls:<12} TP={c_tp} FP={c_fp} FN={c_fn}  P={c_p:.2f} R={c_r:.2f}")
    lines.append("")
    lines.append("LIMITATIONS")
    lines.append("  - The heuristic provider uses colour-blob and skin-tone detection,")
    lines.append("    not a learned object detector. It cannot identify object types")
    lines.append("    beyond coarse categories (vehicle/person) or attribute details.")
    lines.append("  - Test set is small and synthetic (6 cases). Results reflect")
    lines.append("    this fixture, not real-world accuracy. Do not generalize.")
    lines.append("  - No semantic VLM was tested unless a Gemini API key was")
    lines.append("    configured. Heuristic output is NOT a VLM result.")
    lines.append("  - Confidence scores are None for the heuristic provider; no")
    lines.append("    confidence is fabricated.")
    lines.append("")

    summary = "\n".join(lines)
    print(summary)

    out_file = OUTPUT_DIR / "evaluation_results.txt"
    out_file.write_text(summary)
    print(f"\nResults written to: {out_file}")

    # Clean up temp frames.
    for f in tmp_dir.glob("*.jpg"):
        f.unlink(missing_ok=True)
    tmp_dir.rmdir()

    return 0


if __name__ == "__main__":
    sys.exit(main())
