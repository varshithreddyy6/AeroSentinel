import { useCallback, useEffect, useState } from "react";
import { Bell, CheckCircle2, MapPin, Clock, ShieldAlert, Wrench } from "lucide-react";
import { api, errorMessage } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import { PageHeader } from "../components/PageHeader";
import { Badge, EmptyState, ErrorBanner, LoadingState, Modal, severityTone } from "../components/ui";
import type { Alert } from "../types/api";
import { formatLocalTimestamp, formatZonedTimestamp, localZoneLabel } from "../utils/dates";

export default function AlertsPage() {
  const [severity, setSeverity] = useState("");
  const [ackFilter, setAckFilter] = useState("");
  const [selected, setSelected] = useState<Alert | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const { data, loading, refetch, error: fetchError } = useAsync<Alert[]>(
    () =>
      api.get("/alerts", {
        params: {
          severity: severity || undefined,
          acknowledged: ackFilter === "" ? undefined : ackFilter === "true",
          limit: 100,
        },
      }).then((r) => r.data),
    [severity, ackFilter]
  );

  // F-13: surface fetch failures distinctly from the empty state.
  const loadError = fetchError;

  const acknowledge = async (id: string) => {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/alerts/${id}/acknowledge`);
      await refetch();
      refreshOpenCount();
      setSelected((s) => (s && s.id === id ? { ...s, acknowledged: true } : s));
    } catch (e) {
      setError(errorMessage(e, "Failed to acknowledge alert"));
    } finally {
      setBusy(false);
    }
  };

  // Derive the badge from the unfiltered summary so active filters never
  // hide the count of open alerts.
  const [openAlertCount, setOpenAlertCount] = useState(0);
  const refreshOpenCount = useCallback(() => {
    api.get<{ unacknowledged_alerts: number }>("/dashboard/summary")
      .then((r) => setOpenAlertCount(r.data.unacknowledged_alerts ?? 0))
      .catch(() => setOpenAlertCount((data ?? []).filter((a) => !a.acknowledged).length));
  }, [data]);

  useEffect(() => { refreshOpenCount(); }, [refreshOpenCount]);

  const unacknowledged = openAlertCount;

  return (
    <div>
      <PageHeader
        title="Security Alerts"
        description="Rule-based alerts follow correlated events and include evidence plus a recommended next step for operator review."
        actions={
          <button className="btn-ghost" onClick={refetch}>
            Refresh
          </button>
        }
      />

      <div className="mb-4 rounded-xl border border-blue-100 bg-blue-50 px-4 py-3 text-sm text-blue-800">
        <span className="font-semibold">Event observation → configured rule → alert → recommendation.</span>{" "}
        Recommendations are evidence-linked suggestions for a human operator; they do not issue flight commands.
      </div>

      {loadError && <div className="mb-4"><ErrorBanner message={fetchError ?? error} onDismiss={() => { setError(null); if (fetchError) refetch(); }} /></div>}

      <div className="mb-5 flex flex-wrap items-center gap-3">
        <select className="input w-auto" value={severity} onChange={(e) => setSeverity(e.target.value)}>
          <option value="">All severities</option>
          {["critical", "high", "medium", "low"].map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
        <select className="input w-auto" value={ackFilter} onChange={(e) => setAckFilter(e.target.value)}>
          <option value="">All statuses</option>
          <option value="false">Unacknowledged</option>
          <option value="true">Acknowledged</option>
        </select>
        {unacknowledged > 0 && (
          <Badge tone="danger">
            <ShieldAlert className="h-3.5 w-3.5" /> {unacknowledged} unacknowledged
          </Badge>
        )}
      </div>

      {loading ? (
        <LoadingState label="Loading alerts…" />
      ) : fetchError ? (
        <EmptyState
          icon={<Bell className="h-8 w-8" />}
          title="Could not load alerts"
          description="The alerts could not be loaded. Check the backend is running and try again."
        />
      ) : !data || data.length === 0 ? (
        <EmptyState
          icon={<Bell className="h-8 w-8" />}
          title="No alerts"
          description="Alerts appear when the rule engine processes a security event — load a demo scenario or process a video to trigger one."
        />
      ) : (
        <div className="space-y-3">
          {data.map((a) => (
            <div key={a.id} className="card p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <span
                    className={`flex h-10 w-10 items-center justify-center rounded-xl ${
                      a.severity === "high" || a.severity === "critical"
                        ? "bg-red-50 text-danger"
                        : a.severity === "medium"
                        ? "bg-amber-50 text-amber-600"
                        : "bg-blue-50 text-blue-600"
                    }`}
                  >
                    <Bell className="h-5 w-5" />
                  </span>
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="font-display text-sm font-semibold text-ink-900">{a.category}</h3>
                      <Badge tone={severityTone(a.severity)}>{a.severity}</Badge>
                      {a.acknowledged ? (
                        <Badge tone="success">
                          <CheckCircle2 className="h-3.5 w-3.5" /> Acknowledged
                        </Badge>
                      ) : (
                        <Badge tone="warning">Open</Badge>
                      )}
                    </div>
                    <p className="mt-1 max-w-2xl text-sm text-ink-500">{a.message}</p>
                    <p className="mt-1 text-xs text-ink-500">
                      Linked event: <span className="font-medium">{String(a.evidence?.event_category ?? "—")}</span>
                    </p>
                    {(a.evidence?.recommended_action as string | undefined) && (
                      <p className="mt-1.5 flex items-start gap-1.5 text-xs text-ink-600">
                        <Wrench className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        <span><span className="font-semibold">Recommended next step:</span> {String(a.evidence.recommended_action)}</span>
                      </p>
                    )}
                    <p className="mt-1 flex items-center gap-3 text-xs text-ink-400">
                      <span className="flex items-center gap-1">
                        <Clock className="h-3.5 w-3.5" />
                        {formatLocalTimestamp(a.created_at)}
                      </span>
                      {(a.evidence?.event_evidence as { location?: string } | undefined)?.location && (
                        <span className="flex items-center gap-1">
                          <MapPin className="h-3.5 w-3.5" />
                          {String((a.evidence?.event_evidence as { location: string }).location)}
                        </span>
                      )}
                    </p>
                  </div>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <button className="btn-ghost px-3 py-1.5 text-xs" onClick={() => setSelected(a)}>
                    Details
                  </button>
                  {!a.acknowledged && (
                    <button
                      className="btn-primary px-3 py-1.5 text-xs"
                      disabled={busy}
                      onClick={() => acknowledge(a.id)}
                    >
                      Acknowledge
                    </button>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal open={selected !== null} title="Alert detail" onClose={() => setSelected(null)}>
        {selected && (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <p className="text-ink-400">Category</p>
                <p className="font-semibold text-ink-900">{selected.category}</p>
              </div>
              <div>
                <p className="text-ink-400">Severity</p>
                <Badge tone={severityTone(selected.severity)}>{selected.severity}</Badge>
              </div>
              <div>
                <p className="text-ink-400">Linked event</p>
                <p className="font-medium text-ink-900">{String(selected.evidence?.event_category ?? "—")}</p>
              </div>
              <div>
                <p className="text-ink-400">Created</p>
                <p className="font-medium text-ink-900">{formatZonedTimestamp(selected.created_at)}</p>
              </div>
              <div>
                <p className="text-ink-400">Status</p>
                <p className="font-medium text-ink-900">
                  {selected.acknowledged ? "Acknowledged" : "Open"}
                </p>
              </div>
            </div>
            <p className="text-[11px] text-ink-400">
              Displayed times use your browser timezone ({localZoneLabel()}); high-risk rule
              windows use the configured property timezone, stated in the alert message.
            </p>
            <div>
              <p className="text-ink-400">Message</p>
              <p className="mt-1 leading-relaxed text-ink-700">{selected.message}</p>
            </div>
            {(selected.evidence?.recommended_action as string | undefined) && (
              <div>
                <p className="text-ink-400">Recommended next step · human review</p>
                <p className="mt-1 flex items-start gap-1.5 leading-relaxed text-ink-700">
                  <Wrench className="mt-0.5 h-4 w-4 shrink-0" />
                  {String(selected.evidence.recommended_action)}
                </p>
              </div>
            )}
            <div>
              <p className="text-ink-400">Evidence</p>
              <pre className="mt-1 overflow-auto rounded-lg bg-canvas p-3 font-mono text-[11px] leading-relaxed text-ink-700">
                {JSON.stringify(selected.evidence, null, 2)}
              </pre>
            </div>
            {!selected.acknowledged && (
              <button
                className="btn-primary w-full"
                disabled={busy}
                onClick={() => acknowledge(selected.id)}
              >
                Acknowledge alert
              </button>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
