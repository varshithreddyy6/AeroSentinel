import { useState } from "react";
import { FileText, Sparkles, MapPin, Clock } from "lucide-react";
import { api, errorMessage } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import { PageHeader } from "../components/PageHeader";
import { Badge, EmptyState, ErrorBanner, LoadingState, severityTone } from "../components/ui";
import type { SecurityEvent } from "../types/api";
import { formatLocalTime, formatLocalTimestamp } from "../utils/dates";

interface EventSummary {
  event_id: string;
  category: string;
  summary: string;
  generator: string;
  generated_at: string;
  evidence: {
    description: string;
    severity: string;
    location: string;
    frame_count: number;
    alerts: Array<{ id: string; severity: string; acknowledged: boolean }>;
  };
}

export default function EventSummariesPage() {
  const [summaries, setSummaries] = useState<Record<string, EventSummary>>({});
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const { data, loading, error: fetchError, clearError: clearFetchError } = useAsync<SecurityEvent[]>(
    () => api.get("/events", { params: { limit: 50 } }).then((r) => r.data),
    []
  );

  // F-13: surface event-load failures distinctly from the empty state.
  const loadError = fetchError;

  const generate = async (eventId: string) => {
    setPending(eventId);
    setError(null);
    try {
      const res = await api.get<EventSummary>(`/events/${eventId}/summary`);
      setSummaries((prev) => ({ ...prev, [eventId]: res.data }));
    } catch (e) {
      setError(errorMessage(e, "Failed to generate event summary"));
    } finally {
      setPending(null);
    }
  };

  return (
    <div>
      <PageHeader
        title="Contextual Event Summaries"
        description="Interpretive narratives for each security event, generated from the event's stored evidence and linked frame observations. The generator is always labelled."
      />

      {loadError && <div className="mb-4"><ErrorBanner message={fetchError ?? error} onDismiss={() => { setError(null); clearFetchError(); }} /></div>}

      {loading ? (
        <LoadingState label="Loading events…" />
      ) : fetchError ? (
        <EmptyState
          icon={<FileText className="h-8 w-8" />}
          title="Could not load events"
          description="The events could not be loaded. Check the backend is running and try again."
        />
      ) : !data || data.length === 0 ? (
        <EmptyState
          icon={<FileText className="h-8 w-8" />}
          title="No events to summarize"
          description="Generate security events from video processing or demo scenarios first."
        />
      ) : (
        <div className="space-y-4">
          {data.map((e) => {
            const summary = summaries[e.id];
            return (
              <div key={e.id} className="card p-6">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex items-start gap-3">
                    <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
                      <FileText className="h-5 w-5" />
                    </span>
                    <div>
                      <div className="flex items-center gap-2">
                        <h3 className="font-display text-sm font-semibold text-ink-900">{e.category}</h3>
                        <Badge tone={severityTone(e.severity)}>{e.severity}</Badge>
                      </div>
                      <p className="mt-1 flex items-center gap-3 text-xs text-ink-400">
                        <span className="flex items-center gap-1">
                          <MapPin className="h-3.5 w-3.5" /> {e.location || "—"}
                        </span>
                        <span className="flex items-center gap-1">
                          <Clock className="h-3.5 w-3.5" />
                          {formatLocalTimestamp(e.start_time)}
                        </span>
                      </p>
                    </div>
                  </div>
                  {!summary && (
                    <button
                      className="btn-ghost text-xs"
                      disabled={pending === e.id}
                      onClick={() => generate(e.id)}
                    >
                      {pending === e.id ? "Generating…" : "Generate summary"}
                    </button>
                  )}
                </div>

                {summary && (
                  <div className="mt-4 rounded-xl border border-line bg-canvas/50 p-4">
                    <div className="flex items-center gap-1.5 text-xs font-medium text-brand-600">
                      <Sparkles className="h-3.5 w-3.5" />
                      Summary
                      <Badge tone="neutral">{summary.generator}</Badge>
                    </div>
                    <p className="mt-2 text-sm leading-relaxed text-ink-700">{summary.summary}</p>
                    <div className="mt-3 flex flex-wrap gap-3 text-xs text-ink-400">
                      <span>{summary.evidence.frame_count} evidence frame(s)</span>
                      <span>{summary.evidence.alerts.length} linked alert(s)</span>
                      <span>Generated {formatLocalTime(summary.generated_at)}</span>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
