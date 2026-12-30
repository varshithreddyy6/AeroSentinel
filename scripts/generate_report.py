#!/usr/bin/env python3
"""Generate the final AeroSentinel project report as a PDF."""
from __future__ import annotations

from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "reports" / "Drone_Security_Analyst_Final_Report.pdf"

NAVY = colors.HexColor("#16324F")
BLUE = colors.HexColor("#1E4D7B")
LIGHT = colors.HexColor("#EEF3F8")
GREY = colors.HexColor("#44546A")
GREEN = colors.HexColor("#E9F6EF")
ORANGE = colors.HexColor("#A94F00")

base = getSampleStyleSheet()
title = ParagraphStyle("ReportTitle", parent=base["Title"], textColor=NAVY, fontSize=23, leading=28, spaceAfter=8)
subtitle = ParagraphStyle("ReportSubtitle", parent=base["Normal"], textColor=GREY, fontSize=11, leading=15, spaceAfter=14)
center = ParagraphStyle("Center", parent=subtitle, alignment=TA_CENTER)
h1 = ParagraphStyle("ReportH1", parent=base["Heading1"], textColor=NAVY, fontSize=15, leading=19, spaceBefore=13, spaceAfter=6, keepWithNext=True)
h2 = ParagraphStyle("ReportH2", parent=base["Heading2"], textColor=BLUE, fontSize=11.5, leading=14, spaceBefore=8, spaceAfter=4, keepWithNext=True)
body = ParagraphStyle("ReportBody", parent=base["BodyText"], fontSize=9.2, leading=13, textColor=colors.HexColor("#1F2937"), spaceAfter=5)
small = ParagraphStyle("ReportSmall", parent=body, fontSize=8, leading=10, textColor=GREY, spaceAfter=3)
cell = ParagraphStyle("TableCell", parent=body, fontSize=7.8, leading=10, spaceAfter=0)
cell_bold = ParagraphStyle("TableCellBold", parent=cell, fontName="Helvetica-Bold", textColor=NAVY)
cell_header = ParagraphStyle("TableHeader", parent=cell, fontName="Helvetica-Bold", textColor=colors.white)


def para(value: str, style=cell) -> Paragraph:
    return Paragraph(escape(str(value)).replace("\n", "<br/>"), style)


def table(rows, widths, *, header=True, font_size=7.8, green_rows=()):
    wrapped = []
    for ri, row in enumerate(rows):
        wrapped_row = []
        for value in row:
            if isinstance(value, Paragraph):
                wrapped_row.append(value)
            else:
                wrapped_row.append(para(value, cell_header if header and ri == 0 else cell))
        wrapped.append(wrapped_row)
    result = Table(wrapped, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT", splitByRow=1)
    rules = [
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#D7E0EA")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if header:
        rules.append(("BACKGROUND", (0, 0), (-1, 0), NAVY))
    for row_index in green_rows:
        rules.append(("BACKGROUND", (0, row_index), (-1, row_index), GREEN))
    result.setStyle(TableStyle(rules))
    return result


def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#D7E0EA"))
    canvas.setLineWidth(0.5)
    canvas.line(2 * cm, 1.45 * cm, A4[0] - 2 * cm, 1.45 * cm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(GREY)
    canvas.drawString(2 * cm, 1.05 * cm, "AeroSentinel · local prototype · simulated telemetry")
    canvas.drawRightString(A4[0] - 2 * cm, 1.05 * cm, f"Page {doc.page}")
    canvas.restoreState()


story = []

# Cover and executive summary.
story += [
    Spacer(1, 3.6 * cm),
    Paragraph("Drone Security Analyst Agent", title),
    Paragraph("AeroSentinel — Final Project Report", subtitle),
    Spacer(1, 0.8 * cm),
    Paragraph("A locally runnable prototype for evidence-led video review, simulated telemetry, rule-based alerts, and database-backed analyst workflows.", body),
    Spacer(1, 0.5 * cm),
    Paragraph("Submission verification · 2026-12-20", small),
    Spacer(1, 1.1 * cm),
]
story.append(Paragraph("1. Executive Summary", h1))
story.append(Paragraph(
    "AeroSentinel combines a React/TypeScript interface, FastAPI services, and SQLite with FTS5. "
    "It ingests local video, extracts frames through OpenCV, stores searchable observations, correlates "
    "events, produces evidence-linked rule alerts, and answers questions using database-grounded tools. "
    "Telemetry and scenario fixtures are simulated and labelled; no physical aircraft, flight controller, "
    "or live camera was connected.", body))
story.append(Paragraph(
    "Current reruns passed: backend pytest (87), API smoke (49), frontend tests (28), browser E2E (55), "
    "responsive checks (20/20), and the TypeScript/production build. Vite emitted a large-chunk advisory "
    "for a 799.09 kB JavaScript bundle; the build succeeded. The final narrated walkthrough completed "
    "full native Chromium playback at normal speed: 474.895 seconds, 1280×800, 11,872 presented frames, "
    "zero dropped, and no media/page errors. The voice is synthetic; no subjective voice review, independent "
    "ASR transcript, or A/V-sync verdict is claimed.", body))
story.append(table([
    ["Verification area", "Result"],
    ["Backend pytest", "87 passed; one third-party OpenTelemetry deprecation warning"],
    ["API smoke", "49 passed, 0 failed; isolated data directory"],
    ["Frontend / build", "28 Vitest checks passed across 11 files; production build succeeded"],
    ["Browser / responsive", "55 browser E2E checks passed; 20/20 route/viewport checks passed"],
    ["Narrated walkthrough", "474.895 s (7:54.895), H.264/AAC, 1280×800; full Chromium playback ended normally"],
], [4.2 * cm, 10.8 * cm]))

# Product / architecture.
story.append(Paragraph("2. Prototype Scope and Architecture", h1))
story.append(Paragraph(
    "The application is a modular monolith: one FastAPI process, a React single-page frontend, and a "
    "local SQLite database. FTS5 indexes frame captions, object descriptions, and locations; telemetry "
    "is stored separately and joined by session/time. The implementation is not a distributed production "
    "system and makes no production-scale capacity claim.", body))
story.append(table([
    ["#", "Workspace", "Purpose"],
    ["1", "Live Drone Monitoring", "Start/pause/resume/stop simulated telemetry and inspect validated readings."],
    ["2", "Mission Control", "Replay stored frames, telemetry, events, map position, and timeline on a shared mission clock."],
    ["3", "Live Operations", "Replay prerecorded video with simulated telemetry, patrol state, incidents, and tracks."],
    ["4", "Video Analysis", "Upload video/images; extract and analyze frames; persist evidence."],
    ["5", "Telemetry Monitoring", "Inspect battery, altitude, speed, heading, and position history."],
    ["6", "Event Detection & Activity Logs", "Correlate persisted observations into events."],
    ["7", "Security Alerts", "Show rule-generated alerts, linked evidence, recommendations, and acknowledgement state."],
    ["8", "Frame Explorer & Search", "Search indexed frames through FTS5 and structured filters."],
    ["9", "AI Security Analyst", "Answer questions through database-backed tools; deterministic offline planner by default."],
    ["10", "Contextual Event Summaries", "Summarize an event from linked stored evidence."],
    ["11", "Video Summarization", "Build a session recap from persisted frames, events, alerts, and telemetry."],
    ["12", "Demo Scenarios", "Load deterministic simulated scenarios and expected outcomes."],
    ["13", "System Analytics", "Dashboard counts, alert activity, objects, and sessions."],
    ["14", "Testing & System Information", "Health, configuration, database, and test-suite status."],
], [0.7 * cm, 4.4 * cm, 9.9 * cm]))

story.append(Paragraph("Technology choices", h2))
story.append(table([
    ["Layer", "Selection and rationale"],
    ["Backend / data", "FastAPI + Pydantic + SQLAlchemy; SQLite + FTS5 for a local, deterministic, low-setup prototype."],
    ["Frontend", "React + TypeScript + Vite; browser workspace organized around a feature hub."],
    ["Vision", "Offline OpenCV heuristic is the default. Optional Gemini is available when configured; it was not exercised in this verification."],
    ["Analyst", "Deterministic planner uses database-grounded tools offline; optional LangChain/LangGraph ReAct with hosted LLM was not exercised."],
    ["Testing", "pytest, Vitest/React Testing Library, Playwright, and isolated SQLite scalability runs."],
], [3 * cm, 12 * cm]))

story.append(Paragraph("Vision-model discussion (CLIP vs BLIP)", h2))
story.append(Paragraph(
    "CLIP is suited to zero-shot image/text retrieval and fixed-label classification; it is not an open-ended "
    "captioning or event-reasoning system. BLIP/BLIP-2 are more oriented toward caption generation and "
    "vision-language interaction, but require more compute and do not replace event rules or evidence review. "
    "This prototype keeps an offline OpenCV heuristic as its deterministic default and exposes a provider "
    "boundary for optional multimodal analysis. The heuristic is real image processing, not a trained semantic "
    "detector. Any model-reported confidence is not a calibrated probability.", body))

# Search and benchmark.
story.append(Paragraph("3. Indexing and Scalability", h1))
story.append(Paragraph(
    "Frames and detected-object descriptions are synchronized into an FTS5 virtual table through database "
    "triggers. FTS5 was selected for this local prototype because its keyword/phrase search is built into "
    "SQLite and avoids separate indexing infrastructure. Telemetry is queried by session and time; it is not "
    "part of the FTS5 corpus.", body))
story.append(Paragraph(
    "The corrected local benchmark uses production SQLAlchemy models and FTS5 triggers. Each read run "
    "checks the exact frame-row count before timing; search p95 is nearest-rank over 25 queries (five terms × "
    "five repetitions). Results are from one machine and one local SQLite setup.", body))
story.append(table([
    ["Frames", "Insert throughput", "FTS5 p50", "FTS5 p95", "Dashboard p50"],
    ["1,000", "1,658.3 frames/s", "0.371 ms", "0.620 ms", "0.060 ms"],
    ["5,000", "731.0 frames/s", "1.306 ms", "2.310 ms", "0.097 ms"],
    ["10,000", "255.9 frames/s", "3.284 ms", "5.969 ms", "0.150 ms"],
    ["25,000", "104.2 frames/s", "10.202 ms", "23.008 ms", "0.404 ms"],
], [2.4 * cm, 3.2 * cm, 2.6 * cm, 2.6 * cm, 4.2 * cm]))
story.append(Paragraph(
    "At 25,000 frames, the latest p95 of 23.008 ms is below the formal &lt;50 ms feature target but above a "
    "separate 20 ms audit threshold. The stricter threshold is not a stable SLA: a prior corrected run measured "
    "16.661 ms p95 and an earlier run 37.286 ms. These local single-machine results are not production-capacity "
    "evidence. Exact raw benchmark samples are in `reports/scalability_raw_samples.json`; the summary is in "
    "`reports/scalability_results.txt`.", body))

# Verification and media.
story.append(Paragraph("4. Verification and Walkthrough", h1))
story.append(Paragraph(
    "The final narrated asset is `recordings/AeroSentinel_FlytBase_Walkthrough_Final.mp4`: 474.895 s "
    "(7:54.895), 1280×800, H.264/AAC, 25 fps picture and 48 kHz mono audio. The picture and synthetic "
    "narration were uniformly muxed at 1.12×. The file completed a full FFmpeg decode and native Chromium "
    "playback at 1.0×. Chromium reached the end normally with no media or page errors, presented 11,872 frames, "
    "and dropped none. WebAudio RMS sampling found energy in all ten timed cue ranges; energy sampling does "
    "not establish intelligibility or A/V sync.", body))
story.append(Paragraph(
    "The superseded candidate contained a white interstitial near 420 seconds. Fresh decoded-frame checks of "
    "the final candidate show the benchmark page at 420, 450, and 465 seconds, a sign-in page at 470 seconds, "
    "and the public landing page at 472 and 474.75 seconds. This reconciles the timestamped walkthrough claims: "
    "420 seconds is the benchmark, while the sign-in view appears later. The video was not independently "
    "transcribed or given a subjective voice-quality review. The ten cue start/end times are in "
    "`docs/demo_voiceover_script_New.md`; raw capture offsets and processed clip lengths are recorded in "
    "`recordings/recording_timeline_submission.json` and `recordings/narration_new/manifest.json`.", body))
story.append(table([
    ["Check", "Outcome"],
    ["Backend pytest", "87 passed; one third-party deprecation warning; fresh isolated data directory"],
    ["API smoke", "49 passed, 0 failed; fresh isolated data directory"],
    ["Frontend Vitest", "28 passed across 11 test files"],
    ["Generic browser E2E", "55 passed, 0 failed; includes disposable account and protected-route/logout checks"],
    ["Responsive audit", "20/20 route/viewport combinations passed at 375, 768, 1024, and 1440 px"],
    ["Production build", "TypeScript + Vite succeeded; 799.09 kB chunk advisory remains"],
], [4.2 * cm, 10.8 * cm]))
story.append(Paragraph(
    "The original canonical `recordings/AeroSentinel_Demo.mp4` is a separate 7:09.159 H.264/AAC asset and "
    "remains byte-for-byte unchanged (SHA-256: `8880a6c11e4d9d9f1dda5650ad6c14598ef66b731076bc4c8ec1ca6d0f8def5c`). "
    "The final walkthrough and canonical demo should not be conflated.", body))

# Assumptions, limitations and next steps.
story.append(Paragraph("5. Assumptions, Safety, and Limitations", h1))
for item in [
    "<b>Simulated operation.</b> Telemetry and deterministic demo scenarios are labelled simulated. The prototype sends no flight commands and has no physical drone or live aircraft feed.",
    "<b>Heuristic vision.</b> The default OpenCV provider computes visual cues; it is not a trained semantic VLM. Its outputs are not real-world accuracy claims and do not provide calibrated confidence.",
    "<b>Probable repeat-vehicle correlation.</b> Without cross-camera re-identification, repeated sightings are labelled probable, not confirmed identity.",
    "<b>Human review.</b> Alert recommendations are rule-recorded suggestions, not autonomous actions. Analyst responses must be checked against linked evidence.",
    "<b>Optional hosted providers.</b> Gemini vision and the hosted analyst LLM path require API keys and were not exercised in this local verification.",
    "<b>Local deployment.</b> SQLite and a single FastAPI process suit a local prototype, not a validated multi-user production environment.",
    "<b>Media review.</b> The narration is synthetic and not applicant-recorded. No independent ASR, subjective human audition, or dedicated A/V-sync review is claimed.",
]:
    story.append(Paragraph(item, body, bulletText="-"))
story.append(Paragraph("Next steps", h2))
story.append(Paragraph(
    "Evaluate a trained detector or VLM on a representative labelled dataset; calibrate any confidence values; "
    "add stable object re-identification only with suitable ground truth; consider PostgreSQL/object storage for "
    "higher-write multi-user workloads; and replace prerecorded patrol replay with a separately safety-reviewed "
    "streaming integration if a real aircraft is ever in scope.", body))

story.append(Paragraph("6. Deliverables", h1))
story.append(table([
    ["Deliverable", "Location"],
    ["Application", "`backend/` and `frontend/`"],
    ["Setup", "`SETUP.md`"],
    ["Feature specification and architecture", "`docs/feature_spec.md`; `docs/architecture.md`; `docs/diagrams/`"],
    ["QA summary", "`docs/testing.md`; `validation-logs/submission/`"],
    ["Walkthrough video", "`recordings/AeroSentinel_FlytBase_Walkthrough_Final.mp4`"],
    ["Canonical earlier demo", "`recordings/AeroSentinel_Demo.mp4` (unchanged)"],
    ["Voice-over transcript and cue map", "`docs/demo_voiceover_script_New.md`; `recordings/recording_timeline_submission.json`"],
    ["Scalability and fixture-evaluation reports", "`reports/scalability_results.txt`; `reports/evaluation_results.txt`"],
    ["PDF report source", "`scripts/generate_report.py`"],
], [5 * cm, 10 * cm]))
story.append(Spacer(1, 0.3 * cm))
story.append(Paragraph(
    "AI-assisted development note: Arena.ai Agent Mode was used during the completion/review work. "
    "This report does not make an unverified claim about authorship of project code that may predate that work.", small))

OUT.parent.mkdir(parents=True, exist_ok=True)
doc = SimpleDocTemplate(
    str(OUT), pagesize=A4,
    leftMargin=2 * cm, rightMargin=2 * cm,
    topMargin=1.8 * cm, bottomMargin=1.9 * cm,
    title="AeroSentinel — Drone Security Analyst Final Report",
    author="AeroSentinel project team",
    subject="Prototype scope, verification, benchmark, and limitations",
)
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print(f"PDF report generated: {OUT}")
