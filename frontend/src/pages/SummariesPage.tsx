import { useState } from "react";
import { Clock, Sparkles, Layers, Bell, Activity } from "lucide-react";
import { api, errorMessage } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import { PageHeader } from "../components/PageHeader";
import { Badge, EmptyState, ErrorBanner, LoadingState } from "../components/ui";
import type { MonitoringSession } from "../types/api";

interface SessionSummary {
  session_id: string;
  summary: string;
  generator: string;
  generated_at: string;
  evidence: {
    frames_processed: number;
    event_counts: Record<string, number>;
    alert_count: number;
    min_battery_pct: number | null;
    max_altitude_m: number | null;
  };
}

export default function SummariesPage() {
  const [sessionId, setSessionId] = useState("");
  const [summary, setSummary] = useState<SessionSummary | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const { data: sessions, loading, error: fetchError, refetch, clearError: clearFetchError } = useAsync<MonitoringSession[]>(
    () => api.get("/monitoring/sessions").then((r) => r.data),
    []
  );

  // F-13: surface session-load failures distinctly from the empty state.
  const loadError = fetchError;
  const sourceSession = summary
    ? (sessions ?? []).find((session) => session.id === summary.session_id)
    : undefined;

  const generate = async () => {
    if (!sessionId) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.post<SessionSummary>("/analyst/summarize", { session_id: sessionId });
      setSummary(res.data);
    } catch (e) {
      setError(errorMessage(e, "Failed to generate summary"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Video Summarization"
        description="Concise summaries derived from the selected session’s stored frames, events, alerts and telemetry; the source session and generator are shown with the result."
      />

      {loadError && <div className="mb-4"><ErrorBanner message={fetchError ?? error} onDismiss={() => { setError(null); clearFetchError(); }} /></div>}

      <div className="card mb-6 p-5">
        <label className="text-sm font-medium text-ink-700">Monitoring session</label>
        <div className="mt-2 flex flex-col gap-3 sm:flex-row">
          <select className="input sm:w-2/3" value={sessionId} onChange={(e) => setSessionId(e.target.value)}>
            <option value="">Select a session…</option>
            {(sessions ?? []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.name} ({s.status})
              </option>
            ))}
          </select>
          <button className="btn-primary" onClick={generate} disabled={busy || !sessionId}>
            <Sparkles className="h-4 w-4" /> {busy ? "Summarizing…" : "Generate summary"}
          </button>
        </div>
        {loading && <p className="mt-2 text-xs text-ink-400">Loading sessions…</p>}
      </div>

      {!summary ? (
        <EmptyState
          icon={<Clock className="h-8 w-8" />}
          title="No summary yet"
          description="Select a completed monitoring session and generate a summary built from its stored evidence."
        />
      ) : (
        <div className="card p-6">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-brand-600" />
            <h2 className="font-display text-xl font-semibold">Session summary</h2>
            <Badge tone="info">Provider: {summary.generator}</Badge>
          </div>
          <p className="mt-2 text-xs text-ink-500">
            Source session: <span className="font-medium text-ink-700">{sourceSession?.name ?? "Selected stored session"}</span>
          </p>
          <p className="mt-3 leading-relaxed text-ink-700">{summary.summary}</p>

          <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <EvidenceStat icon={Layers} label="Frames processed" value={String(summary.evidence.frames_processed)} />
            <EvidenceStat icon={Bell} label="Alerts generated" value={String(summary.evidence.alert_count)} />
            <EvidenceStat
              icon={Activity}
              label="Min battery"
              value={summary.evidence.min_battery_pct != null ? `${summary.evidence.min_battery_pct}%` : "—"}
            />
            <EvidenceStat
              icon={Activity}
              label="Max altitude"
              value={summary.evidence.max_altitude_m != null ? `${summary.evidence.max_altitude_m} m` : "—"}
            />
          </div>

          {Object.keys(summary.evidence.event_counts).length > 0 && (
            <div className="mt-5">
              <p className="text-xs font-semibold uppercase tracking-wide text-ink-400">
                Event breakdown
              </p>
              <div className="mt-2 flex flex-wrap gap-2">
                {Object.entries(summary.evidence.event_counts).map(([k, v]) => (
                  <Badge key={k} tone="brand">
                    {k}: {v}
                  </Badge>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function EvidenceStat({
  icon: Icon,
  label,
  value,
}: {
  icon: React.ElementType;
  label: string;
  value: string;
}) {
  return (
    <div className="rounded-xl border border-line bg-canvas/50 p-4">
      <div className="flex items-center gap-2 text-ink-400">
        <Icon className="h-4 w-4" />
        <span className="text-xs font-medium">{label}</span>
      </div>
      <p className="mt-1.5 font-display text-xl font-semibold text-ink-900">{value}</p>
    </div>
  );
}
