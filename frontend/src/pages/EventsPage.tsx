import { useState } from "react";
import { ScanSearch, MapPin, Clock, Frame as FrameIcon } from "lucide-react";
import { api, errorMessage } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import { PageHeader } from "../components/PageHeader";
import { Badge, EmptyState, ErrorBanner, LoadingState, Modal, severityTone } from "../components/ui";
import type { SecurityEvent } from "../types/api";
import { formatLocalTimestamp, formatZonedTimestamp, localZoneLabel } from "../utils/dates";

// M2: only categories the backend actually generates (the correlator /
// alert engine never produce person_detected, unauthorized_entry,
// perimeter_activity or suspicious_activity, so those were dead filters).
const CATEGORIES = [
  "vehicle_detected",
  "loitering",
  "repeated_vehicle_entry",
  "restricted_zone_entry",
  "unusual_time_activity",
  "drone_safety_low_battery",
  "drone_safety_high_altitude",
];

export default function EventsPage() {
  const [category, setCategory] = useState("");
  const [severity, setSeverity] = useState("");
  const [selected, setSelected] = useState<SecurityEvent | null>(null);

  const { data, loading, error, refetch, clearError } = useAsync<SecurityEvent[]>(
    () =>
      api.get("/events", {
        params: {
          category: category || undefined,
          severity: severity || undefined,
          limit: 100,
        },
      }).then((r) => r.data),
    [category, severity]
  );

  const eventFrames = selected ? (selected.evidence?.frame_ids as string[] | undefined) ?? [] : [];

  return (
    <div>
      <PageHeader
        title="Event Detection & Activity Logs"
        description="Security events are correlated from observations across time. Repeated observations update a single event instead of creating duplicates."
        actions={
          <button className="btn-ghost" onClick={refetch}>
            Refresh
          </button>
        }
      />

      {error && <div className="mb-4"><ErrorBanner message={error} onDismiss={clearError} /></div>}

      <div className="mb-5 flex flex-wrap gap-3">
        <select className="input w-auto" value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">All categories</option>
          {CATEGORIES.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <select className="input w-auto" value={severity} onChange={(e) => setSeverity(e.target.value)}>
          <option value="">All severities</option>
          {["critical", "high", "medium", "low", "info"].map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </div>

      {loading ? (
        <LoadingState label="Loading events…" />
      ) : !data || data.length === 0 ? (
        <EmptyState
          icon={<ScanSearch className="h-8 w-8" />}
          title="No events recorded"
          description="Process a video or load a demo scenario to generate correlated security events."
        />
      ) : (
        <div className="space-y-3">
          {data.map((e) => (
            <button
              key={e.id}
              onClick={() => setSelected(e)}
              className="card w-full p-5 text-left transition-all hover:border-brand-200 hover:shadow-card-hover"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
                    <ScanSearch className="h-5 w-5" />
                  </span>
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="font-display text-sm font-semibold text-ink-900">{e.category}</h3>
                      <Badge tone={severityTone(e.severity)}>{e.severity}</Badge>
                    </div>
                    <p className="mt-1 max-w-2xl text-sm text-ink-500">{e.description}</p>
                  </div>
                </div>
                <div className="flex shrink-0 flex-col items-end gap-1 text-xs text-ink-400">
                  <span className="flex items-center gap-1">
                    <Clock className="h-3.5 w-3.5" />
                    {formatLocalTimestamp(e.start_time)}
                  </span>
                  {e.location && (
                    <span className="flex items-center gap-1">
                      <MapPin className="h-3.5 w-3.5" />
                      {e.location}
                    </span>
                  )}
                </div>
              </div>
            </button>
          ))}
        </div>
      )}

      <Modal open={selected !== null} title="Event detail" onClose={() => setSelected(null)}>
        {selected && (
          <div className="space-y-4 text-sm">
            <div>
              <p className="text-ink-400">Category</p>
              <p className="font-semibold text-ink-900">{selected.category}</p>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <p className="text-ink-400">Severity</p>
                <Badge tone={severityTone(selected.severity)}>{selected.severity}</Badge>
              </div>
              <div>
                <p className="text-ink-400">Location</p>
                <p className="font-medium text-ink-900">{selected.location || "—"}</p>
              </div>
              <div>
                <p className="text-ink-400">Start</p>
                <p className="font-medium text-ink-900">{formatZonedTimestamp(selected.start_time)}</p>
              </div>
              <div>
                <p className="text-ink-400">End</p>
                <p className="font-medium text-ink-900">
                  {selected.end_time ? formatZonedTimestamp(selected.end_time) : "—"}
                </p>
              </div>
            </div>
            <p className="text-[11px] text-ink-400">
              Displayed times use your browser timezone ({localZoneLabel()}); high-risk rule
              windows use the configured property timezone, stated in the alert message.
            </p>
            <div>
              <p className="text-ink-400">Description</p>
              <p className="mt-1 leading-relaxed text-ink-700">{selected.description}</p>
            </div>
            <div>
              <p className="flex items-center gap-1.5 text-ink-400">
                <FrameIcon className="h-3.5 w-3.5" /> Evidence frames ({eventFrames.length})
              </p>
              <div className="mt-1 flex flex-wrap gap-1.5">
                {eventFrames.map((fid) => (
                  <code key={fid} className="rounded bg-canvas px-2 py-0.5 font-mono text-[11px] text-ink-700">
                    {fid.slice(0, 8)}
                  </code>
                ))}
                {eventFrames.length === 0 && <span className="text-xs text-ink-400">No frame references</span>}
              </div>
            </div>
            <p className="text-[11px] text-ink-400">
              Visit <span className="font-mono">/frames</span> to search these indexed observations.
            </p>
          </div>
        )}
      </Modal>
    </div>
  );
}
