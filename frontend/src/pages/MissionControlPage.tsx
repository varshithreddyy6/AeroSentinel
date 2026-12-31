import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Play,
  Pause,
  ChevronLeft,
  ChevronRight,
  MapPin,
  Battery,
  Mountain,
  Gauge,
  Radar,
  Clock,
  ShieldAlert,
  Activity,
  Layers,
  Plane,
  Cpu,
  History,
} from "lucide-react";
import { api, errorMessage } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import { PageHeader } from "../components/PageHeader";
import { FrameImage } from "../components/FrameImage";
import { Badge, ErrorBanner, EmptyState, LoadingState, StatusDot } from "../components/ui";
import type { MonitoringSession, PatrolTimeline } from "../types/api";
import { formatMissionClock, getMissionClockOriginMs } from "../utils/missionClock";
import { formatLocalTime, parseUtcTimestamp } from "../utils/dates";
import { useThresholds } from "../hooks/useThresholds";

// Site zone definitions for the simulated property map.
const ZONES = [
  { id: "dock", label: "Dock", x: 50, y: 82, type: "dock" },
  { id: "main_gate", label: "Main Gate", x: 18, y: 30, type: "gate" },
  { id: "north_fence", label: "North Fence", x: 50, y: 12, type: "fence" },
  { id: "warehouse", label: "Warehouse", x: 72, y: 40, type: "building" },
  { id: "garage", label: "Garage", x: 85, y: 65, type: "building" },
  { id: "parking", label: "Parking Lot", x: 30, y: 60, type: "lot" },
];

const SEVERITY_COLORS: Record<string, string> = {
  critical: "#DC2626",
  high: "#EA580C",
  medium: "#D97706",
  low: "#2563EB",
  info: "#6B7280",
};

const SEVERITY_LABELS: Record<string, string> = {
  critical: "Critical",
  high: "High",
  medium: "Medium",
  low: "Low",
  info: "Info",
};

export default function MissionControlPage() {
  const [sessions, setSessions] = useState<MonitoringSession[]>([]);
  const thresholds = useThresholds();
  const [sessionId, setSessionId] = useState("");
  const { data: timeline, loading, error: fetchError, refetch } = useAsync<PatrolTimeline>(
    () => api.get<PatrolTimeline>(`/patrol/${sessionId}/timeline`).then((r) => r.data),
    [sessionId],
    { immediate: false, enabled: Boolean(sessionId) }
  );
  const [error, setError] = useState<string | null>(null);
  const [playing, setPlaying] = useState(false);
  const [frameIndex, setFrameIndex] = useState(0);
  const [speed, setSpeed] = useState(1);
  const [selectedEventId, setSelectedEventId] = useState<string | null>(null);
  const playTimer = useRef<ReturnType<typeof setInterval> | undefined>(undefined);

  // Load sessions on mount.
  useEffect(() => {
    api
      .get<MonitoringSession[]>("/monitoring/sessions")
      .then((r) => {
        setSessions(r.data);
        if (r.data.length > 0) setSessionId(r.data[0].id);
      })
      .catch((e) => setError(errorMessage(e, "Failed to load sessions")));
  }, []);

  // Reset frame index when timeline changes.
  useEffect(() => {
    if (timeline) {
      setFrameIndex(0);
      setSelectedEventId(null);
    }
  }, [timeline]);

  // Auto-play / auto-advance frames.
  useEffect(() => {
    if (!playing || !timeline || timeline.frames.length === 0) return;
    playTimer.current = setInterval(() => {
      setFrameIndex((prev) => {
        if (prev >= timeline.frames.length - 1) {
          setPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, Math.max(300, 1500 / speed));
    return () => {
      if (playTimer.current) clearInterval(playTimer.current);
    };
  }, [playing, speed, timeline]);

  // Current frame + matching telemetry at the same timestamp.
  const currentFrame = timeline?.frames[frameIndex] ?? null;
  const missionClockOriginMs = useMemo(
    () => timeline ? getMissionClockOriginMs(timeline) : null,
    [timeline]
  );
  const currentTelemetry = useMemo(() => {
    if (!currentFrame || !timeline) return null;
    const ts = parseUtcTimestamp(currentFrame.timestamp)?.getTime() ?? 0;
    // Find the telemetry record closest to (but not after) the frame timestamp.
    let best: PatrolTimeline["telemetry"][0] | null = null;
    let bestDelta = Infinity;
    for (const t of timeline.telemetry) {
      const delta = ts - (parseUtcTimestamp(t.timestamp)?.getTime() ?? Number.NaN);
      if (delta >= 0 && delta < bestDelta) {
        bestDelta = delta;
        best = t;
      }
    }
    return best;
  }, [currentFrame, timeline]);

  // Events active at the current frame timestamp.
  const activeEvents = useMemo(() => {
    if (!currentFrame || !timeline) return [];
    const frameTs = parseUtcTimestamp(currentFrame.timestamp)?.getTime() ?? 0;
    return timeline.events.filter((e) => {
      const start = parseUtcTimestamp(e.start_time)?.getTime() ?? Number.NaN;
      const end = e.end_time ? (parseUtcTimestamp(e.end_time)?.getTime() ?? frameTs + 1) : frameTs + 1;
      return frameTs >= start && frameTs <= end;
    });
  }, [currentFrame, timeline]);

  // Timeline markers for the scrubber.
  const timelineMarkers = useMemo(() => {
    if (!timeline) return [];
    const markers: Array<{ ts: number; kind: string; label: string; severity: string | null; ref: string }> = [];
    timeline.frames.forEach((f, i) => {
      markers.push({
        ts: parseUtcTimestamp(f.timestamp)?.getTime() ?? 0,
        kind: "frame",
        label: `Frame ${f.frame_number}`,
        severity: null,
        ref: String(i),
      });
    });
    timeline.events.forEach((e) => {
      markers.push({
        ts: parseUtcTimestamp(e.start_time)?.getTime() ?? 0,
        kind: "event",
        label: e.description.slice(0, 30),
        severity: e.severity,
        ref: e.id,
      });
    });
    return markers.sort((a, b) => a.ts - b.ts);
  }, [timeline]);

  const seekToTime = useCallback(
    (ts: number) => {
      if (!timeline) return;
      // Find the frame closest to the given timestamp.
      let bestIdx = 0;
      let bestDelta = Infinity;
      timeline.frames.forEach((f, i) => {
        const delta = Math.abs(ts - (parseUtcTimestamp(f.timestamp)?.getTime() ?? Number.NaN));
        if (delta < bestDelta) {
          bestDelta = delta;
          bestIdx = i;
        }
      });
      setFrameIndex(bestIdx);
    },
    [timeline]
  );

  const acknowledgeEvent = async (eventId: string) => {
    if (!sessionId) return;
    try {
      await api.post(`/patrol/${sessionId}/acknowledge-event`, null, {
        params: { event_id: eventId },
      });
      refetch();
    } catch (e) {
      setError(errorMessage(e, "Failed to acknowledge event"));
    }
  };

  // Drone position on the map (from current telemetry, normalized to 0-100).
  const dronePos = useMemo(() => {
    if (!currentTelemetry) return null;
    // Map lat/lon to a simple 0-100 coordinate for the SVG map.
    const lat = (currentTelemetry.latitude - 17.39) * 5000;
    const lon = (currentTelemetry.longitude - 78.48) * 5000;
    return { x: Math.max(5, Math.min(95, lon + 50)), y: Math.max(5, Math.min(95, 50 - lat + 50)) };
  }, [currentTelemetry]);

  return (
    <div>
      <PageHeader
        title="Mission Control"
        description="Integrated patrol replay: video frames, telemetry, incidents and timeline synchronized to a single mission clock. SIMULATED patrol data."
        actions={
          <button className="btn-ghost" onClick={() => refetch()}>
            <History className="h-4 w-4" /> Refresh
          </button>
        }
      />

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <label className="text-sm font-medium text-ink-700">Session</label>
        <select className="input w-full sm:w-auto" value={sessionId} onChange={(e) => setSessionId(e.target.value)}>
          <option value="">Select a session…</option>
          {sessions.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name} ({s.status})
            </option>
          ))}
        </select>
        <Badge tone="warning">
          <Cpu className="h-3.5 w-3.5" /> SIMULATED PATROL
        </Badge>
        <Badge tone="info">
          <Clock className="h-3.5 w-3.5" /> T+ elapsed from session start
        </Badge>
        {timeline && (
          <Badge tone="neutral">
            <Radar className="h-3.5 w-3.5" /> {timeline.drone_id}
          </Badge>
        )}
      </div>

      {(error || fetchError) && (
        <div className="mb-4">
          <ErrorBanner message={error ?? fetchError ?? "Unknown error"} onDismiss={() => setError(null)} />
        </div>
      )}

      {!sessionId ? (
        <EmptyState
          icon={<Plane className="h-8 w-8" />}
          title="No session selected"
          description="Start a monitoring session on the Live Drone Monitoring page, or load a demo scenario, then select it above to review the patrol replay."
        />
      ) : loading ? (
        <LoadingState label="Loading patrol timeline…" />
      ) : !timeline ? (
        <EmptyState
          icon={<Plane className="h-8 w-8" />}
          title="No patrol data"
          description="This session has no indexed frames or telemetry yet. Load a demo scenario or upload video to generate patrol data."
        />
      ) : timeline.frames.length === 0 ? (
        <EmptyState
          icon={<Layers className="h-8 w-8" />}
          title="No indexed frames"
          description="This session has no frames to replay. Load a demo scenario or upload and process a video on the Video Analysis page."
        />
      ) : (
        <div className="flex flex-col gap-6 lg:grid lg:grid-cols-3 w-full">
          {/* LEFT: Video replay + controls */}
          <div className="card p-5 lg:col-span-2 min-w-0 w-full max-w-full overflow-hidden">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-display text-base font-semibold">Patrol Replay</h2>
              <Badge tone="info">
                Frame {frameIndex + 1} / {timeline.frames.length}
              </Badge>
            </div>

            {/* Video canvas */}
            <div className="relative overflow-hidden rounded-xl border border-line bg-navy-950 w-full h-48 sm:h-64">
              {currentFrame ? (
                <>
                  <FrameImage
                    frameId={currentFrame.id}
                    alt={`Patrol frame ${currentFrame.frame_number}`}
                    className="h-full w-full object-cover"
                  />
                  {/* SIMULATED RENDER watermark */}
                  <div className="absolute left-3 top-3 rounded bg-navy-950/70 px-2 py-1 text-[10px] font-bold tracking-wider text-amber-300">
                    SIMULATED RENDER
                  </div>
                  {/* Frame metadata overlay */}
                  <div className="absolute bottom-3 left-3 right-3 flex flex-wrap items-center gap-2 text-[11px] text-white/90">
                    <span
                      className="rounded bg-navy-950/70 px-2 py-0.5 font-mono"
                      data-testid="frame-mission-clock"
                    >
                      {formatMissionClock(currentFrame.timestamp, missionClockOriginMs)}
                    </span>
                    {currentFrame.location && (
                      <span className="rounded bg-navy-950/70 px-2 py-0.5">{currentFrame.location}</span>
                    )}
                    {currentFrame.objects.length > 0 && (
                      <span className="rounded bg-navy-950/70 px-2 py-0.5 text-amber-300">
                        {currentFrame.objects.map((o) => o.description).join(", ")}
                      </span>
                    )}
                  </div>
                </>
              ) : (
                <div className="flex h-full items-center justify-center text-sm text-white/50">
                  No frame at this position
                </div>
              )}
            </div>

            {/* Playback controls */}
            <div className="mt-4 flex items-center justify-between gap-3">
              <div className="flex items-center gap-2 flex-wrap">
                <button
                  className="btn-ghost p-2"
                  onClick={() => setFrameIndex((i) => Math.max(0, i - 1))}
                  disabled={frameIndex === 0}
                  aria-label="Previous frame"
                >
                  <ChevronLeft className="h-4 w-4" />
                </button>
                <button
                  className="btn-primary p-2"
                  onClick={() => setPlaying((p) => !p)}
                  aria-label={playing ? "Pause" : "Play"}
                >
                  {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
                </button>
                <button
                  className="btn-ghost p-2"
                  onClick={() => setFrameIndex((i) => Math.min(timeline.frames.length - 1, i + 1))}
                  disabled={frameIndex >= timeline.frames.length - 1}
                  aria-label="Next frame"
                >
                  <ChevronRight className="h-4 w-4" />
                </button>
              </div>
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-xs text-ink-400">Speed:</span>
                <select
                  className="input w-auto py-1 text-xs"
                  value={speed}
                  onChange={(e) => setSpeed(Number(e.target.value))}
                >
                  {[1, 2, 4, 8].map((s) => (
                    <option key={s} value={s}>
                      {s}x
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Frame caption */}
            {currentFrame && (
              <p className="mt-3 text-sm leading-relaxed text-ink-600">{currentFrame.caption}</p>
            )}

            {/* Timeline scrubber */}
            <div className="mt-4">
              <div className="flex items-center justify-between text-xs text-ink-400 mb-1">
                <span>Timeline</span>
                <span className="font-mono">{currentFrame ? formatLocalTime(currentFrame.timestamp) : "—"}</span>
              </div>
              <div className="relative h-12 rounded-lg bg-canvas overflow-hidden">
                {timelineMarkers.length > 0 && (
                  <TimelineScrubber
                    markers={timelineMarkers}
                    currentTs={currentFrame ? (parseUtcTimestamp(currentFrame.timestamp)?.getTime() ?? 0) : 0}
                    onSeek={seekToTime}
                  />
                )}
              </div>
              <div className="mt-2 flex flex-wrap gap-3 text-[10px] text-ink-400">
                <Legend color="#2563EB" label="Frame" />
                <Legend color={SEVERITY_COLORS.critical} label="Critical event" />
                <Legend color={SEVERITY_COLORS.high} label="High event" />
                <Legend color={SEVERITY_COLORS.medium} label="Medium event" />
              </div>
            </div>
          </div>

          {/* RIGHT: Telemetry + map + incidents */}
          <div className="space-y-6">
            {/* Telemetry panel */}
            <div className="card p-5">
              <h2 className="font-display text-base font-semibold mb-3">Drone Telemetry</h2>
              {currentTelemetry ? (
                <div className="grid grid-cols-2 gap-3">
                  <TelemetryStat icon={Battery} label="Battery" value={`${Math.round(currentTelemetry.battery)}%`} tone={currentTelemetry.battery < thresholds.low_battery_pct ? "danger" : undefined} />
                  <TelemetryStat icon={Mountain} label="Altitude" value={`${Math.round(currentTelemetry.altitude)} m`} />
                  <TelemetryStat icon={Gauge} label="Speed" value={`${currentTelemetry.speed.toFixed(1)} m/s`} />
                  <TelemetryStat icon={MapPin} label="Zone" value={currentTelemetry.zone} />
                  <TelemetryStat
                    icon={Clock}
                    label="Mission time"
                    value={formatMissionClock(currentTelemetry.timestamp, missionClockOriginMs)}
                    testId="telemetry-mission-clock"
                  />
                  <TelemetryStat icon={Activity} label="Status" value={currentTelemetry.flight_status} />
                </div>
              ) : (
                <p className="text-sm text-ink-400">No telemetry at this frame.</p>
              )}
            </div>

            {/* Site map */}
            <div className="card p-5">
              <h2 className="font-display text-base font-semibold mb-3">Site Map</h2>
              <SiteMap dronePos={dronePos} activeEvents={activeEvents} />
            </div>

            {/* Active incidents at this frame */}
            <div className="card p-5">
              <h2 className="font-display text-base font-semibold mb-3">Incidents at This Time</h2>
              {activeEvents.length === 0 ? (
                <p className="text-sm text-ink-400">No active incidents at this frame.</p>
              ) : (
                <div className="space-y-2">
                  {activeEvents.map((e) => (
                    <div
                      key={e.id}
                      className={`rounded-lg border p-2.5 ${
                        selectedEventId === e.id ? "border-brand-300 bg-brand-50/40" : "border-line bg-white"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex-1">
                          <div className="flex items-center gap-2">
                            <span
                              className="inline-block h-2 w-2 rounded-full"
                              style={{ background: SEVERITY_COLORS[e.severity] ?? SEVERITY_COLORS.info }}
                            />
                            <span className="text-xs font-semibold text-ink-900">{SEVERITY_LABELS[e.severity] ?? e.severity}</span>
                            <StatusDot status={e.status} />
                          </div>
                          <p className="mt-1 text-xs text-ink-600">{e.description}</p>
                          {e.location && <p className="mt-0.5 text-[10px] text-ink-400">{e.location} · {formatLocalTime(e.start_time)}</p>}
                        </div>
                        {e.status !== "acknowledged" && (
                          <button
                            className="text-[10px] font-medium text-brand-600 hover:text-brand-800"
                            onClick={() => acknowledgeEvent(e.id)}
                          >
                            Ack
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Full incident stream summary */}
            <div className="card p-5">
              <h2 className="font-display text-base font-semibold mb-3 flex items-center gap-2">
                <ShieldAlert className="h-4 w-4" /> Incident Stream
              </h2>
              <div className="flex flex-wrap gap-2 mb-3">
                {Object.entries(timeline.severity_counts).map(([sev, count]) => (
                  <Badge key={sev} tone={sev === "critical" || sev === "high" ? "danger" : sev === "medium" ? "warning" : "neutral"}>
                    {SEVERITY_LABELS[sev] ?? sev}: {count}
                  </Badge>
                ))}
              </div>
              {timeline.events.length === 0 ? (
                <p className="text-sm text-ink-400">No incidents recorded during this patrol.</p>
              ) : (
                <div className="space-y-1.5 max-h-48 overflow-auto">
                  {timeline.events.map((e) => (
                    <button
                      key={e.id}
                      className="flex w-full items-center gap-2 rounded-lg p-2 text-left hover:bg-canvas"
                      onClick={() => {
                        setSelectedEventId(e.id);
                        seekToTime(parseUtcTimestamp(e.start_time)?.getTime() ?? 0);
                      }}
                    >
                      <span
                        className="inline-block h-2 w-2 rounded-full shrink-0"
                        style={{ background: SEVERITY_COLORS[e.severity] ?? SEVERITY_COLORS.info }}
                      />
                      <span className="text-xs text-ink-700 flex-1 truncate">{e.description}</span>
                      <span className="text-[10px] text-ink-400">{formatLocalTime(e.start_time)}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function TelemetryStat({
  icon: Icon,
  label,
  value,
  tone,
  testId,
}: {
  icon: React.ElementType;
  label: string;
  value: string;
  tone?: "danger";
  testId?: string;
}) {
  return (
    <div className="rounded-lg bg-canvas px-3 py-2" data-testid={testId}>
      <div className="flex items-center gap-1.5 text-ink-400">
        <Icon className="h-3.5 w-3.5" />
        <span className="text-[10px] font-medium">{label}</span>
      </div>
      <p className={`mt-1 text-sm font-semibold ${tone === "danger" ? "text-danger" : "text-ink-900"}`}>{value}</p>
    </div>
  );
}

function Legend({ color, label }: { color: string; label: string }) {
  return (
    <span className="flex items-center gap-1">
      <span className="inline-block h-2 w-2 rounded-full" style={{ background: color }} />
      {label}
    </span>
  );
}

function TimelineScrubber({
  markers,
  currentTs,
  onSeek,
}: {
  markers: Array<{ ts: number; kind: string; severity: string | null; label: string }>;
  currentTs: number;
  onSeek: (ts: number) => void;
}) {
  const minTs = markers[0].ts;
  const maxTs = markers[markers.length - 1].ts;
  const range = maxTs - minTs || 1;
  const currentPct = ((currentTs - minTs) / range) * 100;

  return (
    <>
      {/* Event markers */}
      {markers.map((m, i) => {
        const pct = ((m.ts - minTs) / range) * 100;
        const color = m.severity ? SEVERITY_COLORS[m.severity] ?? SEVERITY_COLORS.info : "#2563EB";
        return (
          <button
            key={i}
            className="absolute top-0 h-full"
            style={{ left: `${pct}%`, transform: "translateX(-50%)" }}
            onClick={() => onSeek(m.ts)}
            aria-label={`Seek to ${m.label}`}
          >
            <span className="block h-full w-0.5" style={{ background: color }} />
          </button>
        );
      })}
      {/* Current position indicator */}
      <div
        className="absolute top-0 h-full w-0.5 bg-brand-500 pointer-events-none"
        style={{ left: `${Math.max(0, Math.min(100, currentPct))}%` }}
      />
    </>
  );
}

function SiteMap({
  dronePos,
  activeEvents,
}: {
  dronePos: { x: number; y: number } | null;
  activeEvents: Array<{ location: string }>;
}) {
  return (
    <div className="relative aspect-square overflow-hidden rounded-lg border border-line bg-canvas-2">
      <svg viewBox="0 0 100 100" className="h-full w-full">
        {/* Grid background */}
        <defs>
          <pattern id="grid" width="10" height="10" patternUnits="userSpaceOnUse">
            <path d="M 10 0 L 0 0 0 10" fill="none" stroke="#E4E9F2" strokeWidth="0.3" />
          </pattern>
        </defs>
        <rect width="100" height="100" fill="url(#grid)" />

        {/* Patrol route (dashed) */}
        <polyline
          points="50,82 18,30 50,12 72,40 30,60 85,65 50,82"
          fill="none"
          stroke="#2B62E0"
          strokeWidth="0.5"
          strokeDasharray="2,1.5"
          opacity="0.5"
        />

        {/* Zones */}
        {ZONES.map((z) => (
          <g key={z.id}>
            <circle cx={z.x} cy={z.y} r="4" fill="#E4E9F2" stroke="#9CA3AF" strokeWidth="0.4" />
            <text x={z.x} y={z.y + 1.5} textAnchor="middle" fontSize="2.5" fill="#4B5563">
              {z.label.split(" ")[0]}
            </text>
          </g>
        ))}

        {/* Drone position */}
        {dronePos && (
          <g>
            <circle cx={dronePos.x} cy={dronePos.y} r="2.5" fill="#16A34A" stroke="white" strokeWidth="0.3" />
            <text x={dronePos.x} y={dronePos.y - 3} textAnchor="middle" fontSize="2" fill="#16A34A" fontWeight="bold">
              DRN
            </text>
          </g>
        )}

        {/* Active event pins */}
        {activeEvents.map((e, i) => {
          const zone = ZONES.find((z) => e.location && e.location.includes(z.id.replace("_", " ")));
          const x = zone?.x ?? 50;
          const y = zone?.y ?? 50;
          return (
            <g key={i}>
              <circle cx={x} cy={y} r="2" fill={SEVERITY_COLORS.high} stroke="white" strokeWidth="0.3" />
            </g>
          );
        })}
      </svg>
      <div className="absolute bottom-1 left-1 rounded bg-navy-950/60 px-1.5 py-0.5 text-[9px] text-white/80">
        SIMULATED SITE MAP
      </div>
    </div>
  );
}
