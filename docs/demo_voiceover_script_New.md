# AeroSentinel — Final Demo Voice-over Script

This ten-scene script is synchronized to `recordings/AeroSentinel_FlytBase_Walkthrough_Final.mp4` (**474.895 seconds / 7:54.895**, 1280×800, H.264/AAC). The Playwright raw capture was muxed with synthetic narration at a uniform 1.12× picture/audio rate. The original canonical `recordings/AeroSentinel_Demo.mp4` is preserved unchanged and is a separate asset.

Voice: AI-generated masculine Indian English (`en-IN`), synthetic and not applicant-recorded. Telemetry and scenario fixtures are labelled simulated; the default vision provider is a local OpenCV heuristic, not a trained semantic detector.

The complete final MP4 was decoded and played in native Chromium at 1.0×: 474.895 s, 1280×800, 11,872 presented frames, zero dropped, no media/page errors. WebAudio RMS sampling observed energy in all ten cue ranges. This is not a subjective voice review, independent ASR, or an A/V-sync verdict. The earlier white interstitial around 420 s was resolved in the replacement candidate: the 420 s check shows the benchmark page, and the near-end check shows the public landing page.

## Cue map (final presentation timeline)

| Cue start–end | Scene | Route |
|---|---|---|
| 0:02.048–0:37.071 | Features Hub | `/features` |
| 0:38.287–1:14.741 | Live Drone Monitoring | `/monitoring` |
| 1:15.942–1:51.938 | Deterministic Scenarios | `/demo-scenarios` |
| 1:53.329–2:29.620 | Video Analysis | `/video-analysis` |
| 3:03.364–3:38.473 | Frame Explorer and Search | `/frames` |
| 3:45.109–4:20.554 | Security Alerts and Recommended Actions | `/alerts` |
| 4:39.945–5:13.433 | AI Security Analyst | `/analyst` |
| 5:37.330–6:08.905 | Mission Control Replay | `/mission-control` |
| 6:16.981–6:49.706 | Video Summarization | `/summaries` |
| 6:57.841–7:45.984 | Scalability and Closing | `/scalability.html` |

## Transcript

### 0:02.048–0:37.071 — Features Hub

Welcome to AeroSentinel, a local prototype for drone-security analysis. This feature hub brings together fourteen workspaces for monitoring, investigation, video analysis, and review. The goal is traceability: source video and simulated telemetry become stored observations, searchable evidence, related events, and alerts. The application combines a React interface, FastAPI services, and SQLite full-text search. During this demonstration, all flight telemetry and scenario fixtures are labelled simulated. There is no physical drone or flight controller connected.

### 0:38.287–1:14.741 — Live Drone Monitoring

This monitoring workspace starts a named test session and displays validated battery, altitude, speed, heading, position, and zone values. I start the session, pause and resume the feed, then stop it; the controls follow the recorded session state. Safety rules check configured limits, including a twenty percent battery threshold and a maximum altitude of one hundred twenty metres. The resulting records remain available for later correlation with video frames and events. These readings are simulated test data, not measurements from an aircraft, and no flight command is sent.

### 1:15.942–1:51.938 — Deterministic Scenarios

Next, deterministic scenarios add controlled observations to the same session. The repeated-vehicle example places a blue pickup at the main gate twice and records a probable repeat-entry event. A separate drone-safety example adds low-battery telemetry. Each fixture exercises the application rules and creates records that can be inspected in the alerts and analyst pages. The repeated vehicle is not a confirmed identity, and neither fixture describes a real incident. Scenario results are labelled simulated so they cannot be mistaken for live surveillance or aircraft telemetry.

### 1:53.329–2:29.620 — Video Analysis

Here I process the bundled yard-surveillance clip in this session. The pipeline samples frames with an offline OpenCV heuristic, then stores images, timestamps, captions, object records, and source links. This is real image processing, not a trained semantic detector; labels are heuristic, with no confidence score or verified identity. Live Operations replays the same session's prerecorded video with simulated telemetry; no drone is connected. I start the patrol, pause to check that the frame and T-plus clock freeze, then resume, stop, and reset. Stored evidence remains available for review.

### 3:03.364–3:38.473 — Frame Explorer and Search

Frame Explorer searches persisted evidence instead of running the vision pipeline again. I search for blue pickup truck and review matching frames with their numbers, timestamps, locations, captions, and object details. SQLite FTS five indexes frame text for full-text search, while structured filters can narrow results by object type or zone. Opening a result leads back to its stored image and metadata. These matches help an analyst locate evidence; they do not prove that a vehicle was correctly identified or that two sightings show the same vehicle.

### 3:45.109–4:20.554 — Security Alerts and Recommended Actions

This page brings together alerts created by the event and safety rules. Each card shows the alert type, severity, supporting event information, and a recommended next step. For the simulated low-battery example, the rule suggests initiating a return-to-home sequence and landing at the dock. For a probable repeated vehicle, it suggests checking the visitor list and logging the visit. These recommendations come from configured rules and stored evidence, not an autonomous command. An operator must review the context before acting; the prototype does not control a drone.

### 4:39.945–5:13.433 — AI Security Analyst

The analyst workspace answers questions by retrieving session records through database tools. I ask what action is recommended for the low-battery alert, then request a short session recap. The interface exposes which tools ran and the evidence returned, so the response can be checked against its source. The default planner is deterministic and grounded in the local database. An optional hosted language-model route exists, but it is not exercised in this run. A generated explanation is not a substitute for reviewing the underlying alert and frame evidence.

### 5:37.330–6:08.905 — Mission Control Replay

Mission Control places stored video frames, telemetry, event markers, and drone position on a shared mission clock. I move through the session replay and compare the selected frame with the closest preceding telemetry and timeline events. This joined view helps an operator navigate between related records without switching session context. It is a replay of local stored data, not a live camera feed. The telemetry remains simulated, and the map is a visualization of the test session rather than a live aircraft location.

### 6:16.981–6:49.706 — Video Summarization

The summary workspace builds a concise recap from the selected session's saved frames, events, alerts, and telemetry. I choose the walkthrough session and generate its summary. The page identifies the summarizer and reports available counts, event categories, and telemetry extrema, with the supporting records still inspectable elsewhere in the application. The figures shown describe this particular test run and can vary with the session data. Treat the recap as a navigation aid, then verify any important conclusion against its linked evidence.

### 6:57.841–7:45.984 — Scalability and Closing

The final page shows a local SQLite full-text benchmark at one thousand, five thousand, ten thousand, and twenty-five thousand frames; every search and dashboard run verified the exact row count. At twenty-five thousand, search median was ten point two zero two milliseconds and p95 was twenty-three point zero zero eight. Dashboard median was zero point four zero four milliseconds; inserts ran at one hundred four point two frames per second. This meets the formal fifty-millisecond p95 target, but exceeds the separate twenty-millisecond audit threshold. The prior corrected run measured sixteen point six six one milliseconds p95; an earlier run measured thirty-seven point two eight six, showing load-dependent variation. These local SQLite measurements are not an SLA or production guarantee. The voice is synthetic, not applicant-recorded. Real drone integration, trained vision, and hosted language models remain outside this test.

## Recording and verification notes

- The route-verified capture completed all ten scenes and the ending checks: server-side logout, protected Mission Control redirect, and public landing restoration.
- Raw cue offsets are in `recordings/recording_timeline_submission.json`; measured clip lengths and final presentation offsets are in `recordings/narration_new/manifest.json`.
- The intermediate raw WebM and inspection screenshots are not included in the submission archive.
- The transcript text matches the synthesis inputs after whitespace normalization. This checks supplied text, not an independent speech-to-text transcript.
- The canonical `recordings/AeroSentinel_Demo.mp4` remains byte-for-byte unchanged. The final narrated walkthrough is a separate H.264/AAC MP4.
- All telemetry/scenario fixtures are simulated; the default image-analysis provider is heuristic, not a trained semantic detector. No physical drone or flight controller is connected.
