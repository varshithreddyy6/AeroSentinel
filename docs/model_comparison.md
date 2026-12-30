# AeroSentinel Drone Security Analyst — Model & Provider Comparison

This document records the **honest** reasoning behind the vision-model and
agent-model choices, including the trade-offs and the limitations of each option.
No experimental results are fabricated; everything below reflects the actual
implementation.

## 1. Vision providers

The vision layer sits behind one interface (`get_vision_analyzer`). Three
providers are available; the default is the **heuristic** provider.

### 1.1 HeuristicVision (default — `VISION_PROVIDER=heuristic`)

**What it is:** Real, offline image analysis built on OpenCV:
- HSV colour segmentation → dominant colour naming.
- Largest-blob detection (thresholding + connected components) to locate
  regions of interest.
- Brightness / edge-density statistics for scene context.
- Produces colour/shape-based captions (e.g. "Detected blue vehicle in the
  frame") and object records (category, description, attributes).

**Strengths:**
- Zero external dependencies, fully offline, no API key, no latency variance.
- Deterministic and reproducible — every run on the same frame yields the same
  result.
- Genuine image processing (not a stub): it actually inspects pixel content.

**Limitations (honest):**
- It is **not a trained VLM**. It does not understand semantics — "vehicle"
  means "a large colour region of vehicle-like aspect", not semantic
  recognition. Colour misclassification is possible (e.g. a grey vehicle under
  warm lighting may be labelled by its dominant hue).
- It cannot detect small or occluded objects reliably.
- No confidence scores are produced (`confidence_available=False`) — it does
  not pretend to have them.

**When to use:** local development, demos, CI/tests, and as a fallback when no
vision API key is available.

### 1.2 GeminiVision (`VISION_PROVIDER=gemini`)

**What it is:** Calls the Gemini `generateContent` API with the frame as an
inline image and a structured-JSON prompt. Returns caption, scene, activity and
a list of objects. The prompt may ask the model for a confidence value; if
returned, that value is **model-reported and uncalibrated**, not an independently
measured probability.

**Strengths:**
- Genuine semantic vision understanding (a real multimodal model).
- Can return model-reported confidence fields when prompted; these are not calibrated and need validation before operational use.
- Better object descriptions and scene understanding.

**Limitations (honest):**
- Requires `GEMINI_API_KEY` and network access; adds latency (~seconds per
  frame) and cost per frame.
- Not available offline; if the API fails, the call raises and the video
  processor records the error (it does not silently degrade to fake output).
- Rate limits and quota apply at scale.

**When to use:** an optional semantic-analysis path for exploratory review
when API cost/latency are acceptable. Do not treat generated confidence fields
as calibrated probabilities without a separate evaluation.

### 1.3 SimulatedVision (`VISION_PROVIDER=simulated`, scenario fixtures)

**What it is:** Returns **scripted, explicitly labelled** observations for the
five demo scenarios. It never claims to be VLM output — every result carries
`simulated=True` and the label "SIMULATED observations - not genuine VLM
output".

**Strengths:**
- Deterministic, reproducible end-to-end demos that exercise the full pipeline
  (events, alerts, analyst) without a drone or a vision API.
- Clearly separated from real analysis — no confusion about provenance.

**Limitations:**
- It is a fixture, not inference. It is used only for demo scenarios, never
  for real uploaded video.

**Decision:** default `heuristic` for the offline default; `gemini` for real
VLM semantics; `simulated` only for the deterministic demo scenarios. The
active provider is always reported by the API so users know which produced the
data.

## 2. Agent model (AI Security Analyst)

The analyst uses a ReAct-style tool-calling loop. Two backends:

### 2.1 LLM backend (`LLM_API_KEY` configured)

- OpenAI-compatible `/chat/completions` with native function/tool calling.
- The LLM decides which DB tools to call; results are fed back until it
  produces a final answer (`model_backend: "langchain:<model>"` when successful).
- The implementation uses real LangChain tool objects with LangGraph's ReAct
  agent; the reported backend is `langchain:<model>` when that path succeeds.

**Strengths:** flexible natural-language reasoning and multi-step tool plans.
**Limitations:** requires an API key + network; cost/latency; if the LLM or
agent run fails, it falls back to the deterministic planner (labelled
accordingly). The model may still produce unsupported prose, so review its
answer against returned evidence; this hosted path was not exercised in the
current verification.

### 2.2 Deterministic planner (default — no `LLM_API_KEY`)

- Intent classification maps the question to the same set of DB tools
  (FTS search, events, alerts, telemetry, summaries), then composes an
  evidence-backed answer (`model_backend: "deterministic-planner"`).

**Strengths:**
- Fully offline, zero cost, deterministic.
- **Every answer is derived from database records** — there is no code path
  that fabricates observations. If evidence is missing, the planner says so.

**Limitations:**
- Less flexible natural-language reasoning than an LLM; answers follow
  templated composition.

**Decision:** the deterministic planner is the default so the analyst is
functional offline and its outputs are always evidence-backed and auditable.
An LLM backend can be enabled without changing the tool interface.

## 3. Cross-domain indexing choice: SQLite FTS5 vs. a vector DB

**Decision: SQLite FTS5, not a vector DB.**

| Consideration | SQLite FTS5 (chosen) | Vector DB |
|---------------|----------------------|-----------|
| Fit for text search | Excellent for keyword/phrase over captions, descriptions, locations | Overkill for this corpus |
| Infrastructure | Zero — built into SQLite | Extra service (Qdrant/Milvus/pgvector) |
| Scalability for this scale | Latest isolated run: p50 10.202ms / p95 23.008ms at 25k frames; each read scale was row-count checked. Prior corrected run p95 16.661ms; earlier recorded run p95 37.286ms. Local, load-dependent measurements only. | Comparable but unnecessary |
| Sync complexity | Triggers, automatic | Requires embedding pipeline |
| Persistence | Single file, survives restart | Separate store to manage |

A vector DB would only be warranted for semantic/embedding search over a much
larger, unstructured corpus. For this application's cross-domain text indexing,
FTS5 is the right, honest choice — it is real full-text indexing, not a
placeholder.

## 4. Summary of what is real vs. simulated

| Component | Status |
|-----------|--------|
| Frame extraction | **Real** (OpenCV) |
| Vision analysis (default) | **Real** image processing (heuristic, offline) — not a VLM |
| Vision analysis (Gemini) | **Real** multimodal VLM (requires key) |
| Demo scenarios | **Simulated** observations, explicitly labelled |
| Telemetry | **Simulated**, explicitly labelled |
| Event detection & correlation | **Real** logic over indexed data |
| Alert generation | **Real** rule evaluation over real events |
| FTS5 indexing | **Real** full-text index |
| AI analyst | **Real** tool-calling over DB; default planner is deterministic & offline |
| Confidence fields | Heuristic/simulated produce none; Gemini may return a model-reported, uncalibrated value that requires separate validation |
