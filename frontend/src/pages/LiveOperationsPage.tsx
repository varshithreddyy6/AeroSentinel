import { useCallback, useEffect, useRef, useState } from "react";
import {
  Play,
  Pause,
  Square,
  RotateCcw,
  Plane,
  Battery,
  Mountain,
  Gauge,
  MapPin,
  Clock,
  ShieldAlert,
  Cpu,
  Activity,
  Radar,
  Crosshair,
} from "lucide-react";
import { api, errorMessage } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import { PageHeader } from "../components/PageHeader";
import { Badge, ErrorBanner, EmptyState, LoadingState, StatusDot } from "../components/ui";
import type { MonitoringSession, PatrolStreamStatus } from "../types/api";
import { formatLocalTime } from "../utils/dates";
import { useThresholds } from "../hooks/useThresholds";

const STATE_LABELS: Record<string, { label: string; color: string }> = {
  docked: { label: "Docked", color: "#6B7280" },
  launching: { label: "Launching", color: "#2563EB" },
  patrol: { label: "Patrol", color: "#16A34A" },
  returning: { label: "Returning", color: "#D97706" },
  paused: { label: "Paused", color: "#9333EA" },
  failed: { label: "Failed", color: "#DC2626" },
};

const SEVERITY_COLORS: Record<string, string> = {
  critical: "#DC2626",
  high: "#EA580C",
  medium: "#D97706",
  low: "#2563EB",
  info: "#6B7280",
};

export default function LiveOperationsPage() {
  const [sessions, setSessions] = useState<MonitoringSession[]>([]);
  const thresholds = useThresholds();
  const [sessionId, setSessionId] = useState("");
  const [status, setStatus] = useState<PatrolStreamStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [speed, setSpeed] = useState(1);
  const [sampleInterval, setSampleInterval] = useState(2);
  const [recentEvents, setRecentEvents] = useState<Array<{ id: string; severity: string; description: string; start_time: string; location: string; status: string; category: string }>>([]);
  const [recentTracks, setRecentTracks] = useState<Array<{ track_id: string; category: string; description: string; last_seen: string; movement_state: string }>>([]);
  const [telemetry, setTelemetry] = useState<Array<{ timestamp: string; zone: string; altitude: number; battery: number; speed: number; heading: number; flight_status: string }>>([]);
  const pollRef = useRef<ReturnType<typeof setInterval> | undefined>(undefined);
  const statusGenerationRef = useRef(0);
  const statusRequestIdRef = useRef(0);
  const appliedStatusRequestIdRef = useRef(0);
  const selectedSessionIdRef = useRef("");
  const streamRetryRef = useRef(false);
  const [streamUrl, setStreamUrl] = useState("");
  // After Reset, persisted DB telemetry/tracks belong to the previous run;
  // label them explicitly so the T+0 clock does not imply they are live.
  const [historicalAfterReset, setHistoricalAfterReset] = useState(false);

  // Load sessions on mount.
  useEffect(() => {
    api
      .get<MonitoringSession[]>("/monitoring/sessions")
      .then((r) => {
        const list = r.data ?? [];
        setSessions(list);
        if (list.length > 0) {
          selectedSessionIdRef.current = list[0].id;
          setSessionId(list[0].id);
        }
      })
      .catch((e) => setError(errorMessage(e, "Failed to load sessions")));
  }, []);

  // Poll status + data when session changes or patrol is running.
  const refresh = useCallback(async () => {
    if (!sessionId) return;
    const generation = statusGenerationRef.current;
    const requestId = ++statusRequestIdRef.current;
    const isCurrentRequest = () =>
      generation === statusGenerationRef.current && requestId >= appliedStatusRequestIdRef.current;
    try {
      const [st, ev, tm] = await Promise.all([
        api.get<PatrolStreamStatus>(`/patrol-stream/${sessionId}/status`),
        api.get<{ results: typeof recentEvents }>(`/events`, { params: { session_id: sessionId, limit: 10 } }),
        api.get<{ results: typeof telemetry }>(`/telemetry`, { params: { session_id: sessionId, limit: 5 } }),
      ]);
      // Ignore polls from before a session change/lifecycle action, and ignore
      // late responses only after a newer request has actually been applied.
      // This preserves ordering without starving the UI when polls overlap.
      if (!isCurrentRequest()) return;
      appliedStatusRequestIdRef.current = requestId;
      setStatus(st.data);
      setRecentEvents(ev.data?.results ?? []);
      setTelemetry(tm.data?.results ?? []);
      // Tracks
      api.get<{ results: typeof recentTracks }>(`/patrol/${sessionId}/tracks`, { params: { limit: 12 } })
        .then((tr) => {
          if (isCurrentRequest()) setRecentTracks(tr.data?.results ?? []);
        })
        .catch(() => {
          if (isCurrentRequest()) setRecentTracks([]);
        });
    } catch (e) {
      if (isCurrentRequest()) {
        appliedStatusRequestIdRef.current = requestId;
        setError(errorMessage(e, "Failed to refresh status"));
      }
    }
  }, [sessionId]);

  useEffect(() => {
    if (!sessionId) return;
    refresh();
    pollRef.current = setInterval(refresh, 3000);
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, [sessionId, refresh]);

  // Browser <img> requests cannot attach Authorization headers. Request a
  // short-lived, session-bound stream URL only while the patrol is active.
  useEffect(() => {
    setStreamUrl("");
    if (!sessionId || !status || !["launching", "patrol", "returning", "paused"].includes(status.state)) {
      return;
    }
    let cancelled = false;
    api.get<{ url: string }>(`/patrol-stream/${sessionId}/stream-token`)
      .then((response) => {
        if (!cancelled) setStreamUrl(response.data.url);
      })
      .catch((e) => {
        if (!cancelled) setError(errorMessage(e, "Could not authorize the simulated stream"));
      });
    return () => { cancelled = true; };
  }, [sessionId, status?.state]);

  const retryStream = useCallback(() => {
    if (!sessionId || streamRetryRef.current) return;
    streamRetryRef.current = true;
    window.setTimeout(() => { streamRetryRef.current = false; }, 3000);
    api.get<{ url: string }>(`/patrol-stream/${sessionId}/stream-token`)
      .then((response) => setStreamUrl(response.data.url))
      .catch((e) => setError(errorMessage(e, "Could not reconnect the simulated stream")));
  }, [sessionId]);

  const applyPatrolResponse = (
    actionSessionId: string,
    data: PatrolStreamStatus,
  ) => {
    if (actionSessionId !== selectedSessionIdRef.current) return;
    // Invalidate polls started before this lifecycle action while allowing
    // newer polls to commit even if requests happen to overlap.
    statusGenerationRef.current += 1;
    appliedStatusRequestIdRef.current = statusRequestIdRef.current;
    setStatus(data);
    void refresh();
  };

  const startPatrol = async () => {
    if (!sessionId) return;
    const actionSessionId = sessionId;
    setHistoricalAfterReset(false);
    setError(null);
    try {
      const response = await api.post<PatrolStreamStatus>("/patrol-stream/start", {
        session_id: actionSessionId,
        sample_interval: sampleInterval,
        speed,
      });
      applyPatrolResponse(actionSessionId, response.data);
    } catch (e) {
      if (actionSessionId === selectedSessionIdRef.current) {
        setError(errorMessage(e, "Failed to start patrol"));
      }
    }
  };

  const pausePatrol = async () => {
    if (!sessionId) return;
    const actionSessionId = sessionId;
    try {
      const response = await api.post<PatrolStreamStatus>(`/patrol-stream/${actionSessionId}/pause`, null);
      applyPatrolResponse(actionSessionId, response.data);
    } catch (e) {
      if (actionSessionId === selectedSessionIdRef.current) setError(errorMessage(e, "Failed to pause"));
    }
  };

  const resumePatrol = async () => {
    if (!sessionId) return;
    const actionSessionId = sessionId;
    try {
      const response = await api.post<PatrolStreamStatus>(`/patrol-stream/${actionSessionId}/resume`, null);
      applyPatrolResponse(actionSessionId, response.data);
    } catch (e) {
      if (actionSessionId === selectedSessionIdRef.current) setError(errorMessage(e, "Failed to resume"));
    }
  };

  const stopPatrol = async () => {
    if (!sessionId) return;
    const actionSessionId = sessionId;
    try {
      const response = await api.post<PatrolStreamStatus>(`/patrol-stream/${actionSessionId}/stop`, null);
      applyPatrolResponse(actionSessionId, response.data);
    } catch (e) {
      if (actionSessionId === selectedSessionIdRef.current) setError(errorMessage(e, "Failed to stop"));
    }
  };

  const resetPatrol = async () => {
    if (!sessionId) return;
    const actionSessionId = sessionId;
    try {
      const response = await api.post<PatrolStreamStatus>(`/patrol-stream/${actionSessionId}/reset`, null);
      setHistoricalAfterReset(true);
      applyPatrolResponse(actionSessionId, response.data);
    } catch (e) {
      if (actionSessionId === selectedSessionIdRef.current) {
        setError(errorMessage(e, "Failed to reset patrol"));
      }
    }
  };

  const stateInfo = status ? STATE_LABELS[status.state] ?? { label: status.state, color: "#6B7280" } : null;
  const isPatrolActive = Boolean(status && ["launching", "patrol", "returning", "paused"].includes(status.state));
  const canPause = Boolean(status?.running && ["launching", "patrol", "returning"].includes(status.state));
  const canResume = Boolean(status?.running && status.state === "paused");

  return (
    <div>
      <PageHeader
        title="Live Operations"
        description="Integrated simulated-live patrol: real frame-by-frame video analysis, synchronized telemetry, mission state machine, incidents and object tracks. SIMULATED PATROL — prerecorded video, not a physical drone feed."
        actions={
          <button className="btn-ghost" onClick={refresh}>
            <Activity className="h-4 w-4" /> Refresh
          </button>
        }
      />

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <label className="text-sm font-medium text-ink-700">Session</label>
        <select className="input w-full sm:w-auto" value={sessionId} onChange={(e) => {
          const nextSessionId = e.target.value;
          selectedSessionIdRef.current = nextSessionId;
          statusGenerationRef.current += 1;
          appliedStatusRequestIdRef.current = statusRequestIdRef.current;
          setSessionId(nextSessionId);
          setStatus(null);
          setStreamUrl("");
          setError(null);
        }}>
          <option value="">Select a session…</option>
          {sessions.map((s) => (
            <option key={s.id} value={s.id}>{s.name} ({s.status})</option>
          ))}
        </select>
        <Badge tone="warning"><Cpu className="h-3.5 w-3.5" /> SIMULATED PATROL</Badge>
        {stateInfo && status && (
          <Badge tone={status.state === "patrol" ? "success" : status.state === "failed" ? "danger" : status.state === "paused" ? "info" : "neutral"}>
            <Radar className="h-3.5 w-3.5" /> Mission: {stateInfo.label}
          </Badge>
        )}
        {status && (
          <Badge tone="neutral">
            Frame {status.frame_index} · T+{Math.round(status.mission_time_seconds)}s
          </Badge>
        )}
      </div>

      {error && (
        <div className="mb-4">
          <ErrorBanner message={error} onDismiss={() => setError(null)} />
        </div>
      )}

      {!sessionId ? (
        <EmptyState
          icon={<Plane className="h-8 w-8" />}
          title="No session selected"
          description="Start a monitoring session on the Live Drone Monitoring page, or load a demo scenario, then select it above to run a simulated live patrol."
        />
      ) : (
        <div className="flex flex-col gap-6 lg:grid lg:grid-cols-3 w-full">
          {/* LEFT: Video stream + mission controls */}
          <div className="card p-5 lg:col-span-2 min-w-0 w-full max-w-full overflow-hidden">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-display text-base font-semibold">Simulated Live Feed</h2>
              <Badge tone="warning">PRERECORDED VIDEO</Badge>
            </div>

            {/* MJPEG video */}
            <div className="relative overflow-hidden rounded-xl border border-line bg-navy-950 w-full h-48 sm:h-64">
              {streamUrl ? (
                <img
                  src={streamUrl}
                  alt="Simulated live patrol feed"
                  className="h-full w-full object-cover"
                  onError={() => {
                    setError("Stream connection interrupted. Reauthorizing the simulated feed…");
                    setStreamUrl("");
                    retryStream();
                  }}
                />
              ) : (
                <div className="flex h-full flex-col items-center justify-center gap-1 text-sm text-white/50">
                  <span>No active stream</span>
                  <span className="text-xs">Run Patrol to open the prerecorded simulated feed.</span>
                </div>
              )}
              {/* Persistent watermark */}
              <div className="absolute left-3 top-3 rounded bg-navy-950/70 px-2 py-1 text-[10px] font-bold tracking-wider text-amber-300">
                SIMULATED RENDER
              </div>
              <div className="absolute right-3 top-3 rounded bg-navy-950/70 px-2 py-1 text-[10px] font-bold text-amber-300">
                LIVE OPS
              </div>
            </div>

            {/* Mission controls */}
            <div className="mt-4 flex items-center justify-between gap-3 flex-wrap">
              <div className="flex items-center gap-2 flex-wrap">
                <button className="btn-primary" onClick={startPatrol} disabled={isPatrolActive || status?.running}>
                  <Play className="h-4 w-4" /> Run Patrol
                </button>
                <button className="btn-ghost" onClick={pausePatrol} disabled={!canPause}>
                  <Pause className="h-4 w-4" /> Pause
                </button>
                <button className="btn-ghost" onClick={resumePatrol} disabled={!canResume}>
                  <Play className="h-4 w-4" /> Resume
                </button>
                <button className="btn-ghost" onClick={stopPatrol} disabled={!isPatrolActive}>
                  <Square className="h-4 w-4" /> Stop
                </button>
                <button className="btn-ghost" onClick={resetPatrol} disabled={!status}>
                  <RotateCcw className="h-4 w-4" /> Reset
                </button>
              </div>
              <div className="flex items-center gap-2 flex-wrap">
                <label className="text-xs text-ink-400">Speed</label>
                <select className="input w-auto py-1 text-xs" value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
                  {[0.25, 0.5, 1, 2, 4, 8].map((s) => (
                    <option key={s} value={s}>{s}x</option>
                  ))}
                </select>
                <label className="text-xs text-ink-400">Sample</label>
                <select className="input w-auto py-1 text-xs" value={sampleInterval} onChange={(e) => setSampleInterval(Number(e.target.value))}>
                  {[1, 2, 4].map((s) => (
                    <option key={s} value={s}>{s}s</option>
                  ))}
                </select>
              </div>
            </div>

            {/* Mission progress */}
            {status && (
              <div className="mt-3">
                <div className="flex items-center justify-between text-xs text-ink-400 mb-1">
                  <span>Mission progress</span>
                  <span className="font-mono">{Math.round((status.mission_time_seconds / (status.duration_seconds || 1)) * 100)}%</span>
                </div>
                <div className="h-2 rounded-lg bg-canvas overflow-hidden">
                  <div
                    className="h-full rounded-lg transition-all"
                    style={{
                      width: `${Math.min(100, (status.mission_time_seconds / (status.duration_seconds || 1)) * 100)}%`,
                      background: stateInfo?.color || "#2563EB",
                    }}
                  />
                </div>
              </div>
            )}
          </div>

          {/* RIGHT: Telemetry + incidents + tracks */}
          <div className="space-y-6">
            {/* Telemetry strip */}
            <div className="card p-5">
              <div className="mb-3 flex flex-wrap items-center gap-2">
                <h2 className="font-display text-base font-semibold">Drone Telemetry</h2>
                {historicalAfterReset && <Badge tone="warning">Last run · historical evidence</Badge>}
              </div>
              {telemetry.length > 0 ? (
                <div className="grid grid-cols-2 gap-3">
                  <TelemetryStat icon={Battery} label="Battery" value={`${Math.round(telemetry[0].battery)}%`} tone={telemetry[0].battery < thresholds.low_battery_pct ? "danger" : undefined} />
                  <TelemetryStat icon={Mountain} label="Altitude" value={`${Math.round(telemetry[0].altitude)} m`} />
                  <TelemetryStat icon={Gauge} label="Speed" value={`${telemetry[0].speed.toFixed(1)} m/s`} />
                  <TelemetryStat icon={MapPin} label="Zone" value={telemetry[0].zone} />
                  <TelemetryStat icon={Clock} label="Mission time" value={`${Math.round(status?.mission_time_seconds ?? 0)}s`} />
                  <TelemetryStat icon={Activity} label="Status" value={telemetry[0].flight_status} />
                </div>
              ) : (
                <p className="text-sm text-ink-400">No telemetry yet. Run a patrol to generate synchronized telemetry.</p>
              )}
              <p className="mt-2 text-[10px] text-ink-400">SIMULATED telemetry — not physical drone data.</p>
            </div>

            {/* Mission state machine */}
            <div className="card p-5">
              <h2 className="font-display text-base font-semibold mb-3">Mission State</h2>
              <div className="flex items-center justify-between gap-1">
                {["docked", "launching", "patrol", "returning", "docked"].map((s, i) => {
                  // Only highlight the final Docked step once a patrol has run;
                  // otherwise both Docked nodes would be active at once.
                  const hasRun = Boolean(status && (status.frame_index > 0 || status.mission_time_seconds > 0));
                  const isCurrent = status?.state === s && !(i === 0 && hasRun);
                  const isCompleted = i === 0 && hasRun;
                  const fill = isCurrent
                    ? (STATE_LABELS[s]?.color || "#6B7280")
                    : isCompleted ? "#10B981" : "#E4E9F2";
                  return (
                    <div key={i} className="flex flex-1 items-center">
                      <div
                        className="flex h-8 w-8 items-center justify-center rounded-full text-[10px] font-bold"
                        style={{ background: fill, color: isCurrent || isCompleted ? "#fff" : "#9CA3AF" }}
                      >
                        {i + 1}
                      </div>
                      {i < 4 && <div className={`h-0.5 flex-1 ${isCurrent ? "bg-ink-300" : "bg-line"}`} />}
                    </div>
                  );
                })}
              </div>
              <div className="mt-2 flex flex-wrap justify-between gap-1 text-[10px] text-ink-400">
                <span>Docked</span>
                <span>Launching</span>
                <span>Patrol</span>
                <span>Returning</span>
                <span>Docked</span>
              </div>
            </div>

            {/* Incident stream */}
            <div className="card p-5">
              <h2 className="font-display text-base font-semibold mb-3 flex items-center gap-2">
                <ShieldAlert className="h-4 w-4" /> Incident Stream
              </h2>
              {recentEvents.length === 0 ? (
                <p className="text-sm text-ink-400">No incidents yet. Events appear as the patrol progresses.</p>
              ) : (
                <div className="space-y-2 max-h-48 overflow-auto">
                  {recentEvents.map((e) => (
                    <div key={e.id} className="rounded-lg border border-line bg-white p-2.5">
                      <div className="flex items-center gap-2">
                        <span className="inline-block h-2 w-2 rounded-full" style={{ background: SEVERITY_COLORS[e.severity] ?? SEVERITY_COLORS.info }} />
                        <span className="text-xs font-semibold text-ink-900">{e.category}</span>
                        <StatusDot status={e.status} />
                      </div>
                      <p className="mt-1 text-xs text-ink-600">{e.description}</p>
                      {e.location && <p className="mt-0.5 text-[10px] text-ink-400">{e.location} · {formatLocalTime(e.start_time)}</p>}
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Object tracks */}
            <div className="card p-5">
              <h2 className="font-display text-base font-semibold mb-3 flex items-center gap-2">
                <Crosshair className="h-4 w-4" /> Object Tracks
                {historicalAfterReset && <Badge tone="warning">Last run</Badge>}
              </h2>
              {recentTracks.length === 0 ? (
                <p className="text-sm text-ink-400">No tracks yet. Tracks persist across frames during a patrol.</p>
              ) : (
                <div className="space-y-1.5 max-h-40 overflow-auto">
                  {recentTracks.map((t) => (
                    <div key={t.track_id} className="flex items-center justify-between rounded-lg bg-canvas px-3 py-1.5 text-xs">
                      <div className="flex items-center gap-2">
                        <span className="font-mono font-semibold text-brand-600">{t.track_id}</span>
                        <span className="text-ink-600">{t.category} · {t.description}</span>
                      </div>
                      <span className="text-[10px] text-ink-400">{t.movement_state}</span>
                    </div>
                  ))}
                </div>
              )}
              <p className="mt-2 text-[10px] text-ink-400">Track matching is deterministic within a session — not cross-camera re-identification.</p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function TelemetryStat({ icon: Icon, label, value, tone }: { icon: React.ElementType; label: string; value: string; tone?: "danger" }) {
  return (
    <div className="rounded-lg bg-canvas px-3 py-2">
      <div className="flex items-center gap-1.5 text-ink-400">
        <Icon className="h-3.5 w-3.5" />
        <span className="text-[10px] font-medium">{label}</span>
      </div>
      <p className={`mt-1 text-sm font-semibold ${tone === "danger" ? "text-danger" : "text-ink-900"}`}>{value}</p>
    </div>
  );
}
