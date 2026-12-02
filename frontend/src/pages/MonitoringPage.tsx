import { useCallback, useEffect, useState } from "react";
import {
  Radar,
  Play,
  Pause,
  Square,
  Battery,
  Mountain,
  Gauge,
  Compass,
  MapPin,
  TriangleAlert,
  CircleCheck,
} from "lucide-react";
import { api, errorMessage } from "../services/api";
import { PageHeader } from "../components/PageHeader";
import { Badge, ErrorBanner, LoadingState, StatusDot } from "../components/ui";
import type { MonitoringSession, Telemetry } from "../types/api";

interface StatusPayload {
  active: boolean;
  session: MonitoringSession | null;
  latest_telemetry: Telemetry | null;
  simulation_label: string;
}

export default function MonitoringPage() {
  const [status, setStatus] = useState<StatusPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sessionName, setSessionName] = useState("Property daily monitoring");
  const [validationNotes, setValidationNotes] = useState<string[]>([]);

  const refresh = useCallback(async () => {
    try {
      const res = await api.get<StatusPayload>("/monitoring/status");
      setStatus(res.data);
      setLoading(false);
      setError(null);
      if (res.data.latest_telemetry) {
        const t = res.data.latest_telemetry;
        const notes: string[] = [];
        if (!(t.latitude >= -90 && t.latitude <= 90)) notes.push("Invalid latitude");
        if (!(t.longitude >= -180 && t.longitude <= 180)) notes.push("Invalid longitude");
        if (t.altitude < 0 || t.altitude > 1000) notes.push("Altitude out of range");
        if (t.battery < 0 || t.battery > 100) notes.push("Battery out of range");
        if (!(t.heading >= 0 && t.heading <= 360)) notes.push("Invalid heading");
        if (notes.length) {
          setValidationNotes(notes);
        } else if (t.battery < 20) {
          setValidationNotes([`Battery below the 20% safety threshold: ${t.battery}%`]);
        } else if (t.altitude > 120) {
          setValidationNotes([`Altitude above the 120m limit: ${t.altitude}m`]);
        } else {
          setValidationNotes([]);
        }
      }
    } catch (e) {
      setError(errorMessage(e, "Failed to load monitoring status"));
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  // Poll while a simulation is running.
  useEffect(() => {
    if (status?.active) {
      const id = setInterval(refresh, 2000);
      return () => clearInterval(id);
    }
  }, [status?.active, refresh]);

  const act = async (action: "start" | "pause" | "resume" | "stop") => {
    setBusy(true);
    setError(null);
    try {
      if (action === "start") {
        await api.post("/monitoring/start", { name: sessionName });
      } else {
        await api.post(`/monitoring/${action}`);
      }
      await refresh();
    } catch (e) {
      setError(errorMessage(e, "Monitoring action failed"));
    } finally {
      setBusy(false);
    }
  };

  const t = status?.latest_telemetry ?? null;
  const active = status?.active ?? false;

  return (
    <div>
      <PageHeader
        title="Live Drone Monitoring"
        description="Control a simulated drone monitoring session and watch validated telemetry stream in real time. All telemetry in this deployment is SIMULATED."
      />

      {error && <div className="mb-4"><ErrorBanner message={error} onDismiss={() => setError(null)} /></div>}

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Control panel */}
        <div className="card p-6 lg:col-span-1">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-xl font-semibold">Session control</h2>
            <StatusDot status={status?.session?.status ?? "idle"} />
          </div>
          <label className="mt-4 block text-sm font-medium text-ink-700">Session name</label>
          <input
            className="input mt-1.5"
            value={sessionName}
            onChange={(e) => setSessionName(e.target.value)}
          />
          <div className="mt-5 grid grid-cols-2 gap-2">
            <button onClick={() => act("start")} disabled={busy || active} className="btn-primary">
              <Play className="h-4 w-4" /> Start
            </button>
            <button onClick={() => act("pause")} disabled={busy || !active} className="btn-ghost">
              <Pause className="h-4 w-4" /> Pause
            </button>
            <button onClick={() => act("resume")} disabled={busy || !active} className="btn-ghost">
              <Play className="h-4 w-4" /> Resume
            </button>
            <button onClick={() => act("stop")} disabled={busy || !active} className="btn-danger">
              <Square className="h-4 w-4" /> Stop
            </button>
          </div>
          {loading ? (
            <LoadingState label="Loading status…" />
          ) : (
            <div className="mt-5 space-y-2 text-sm">
              <Row label="Session ID" value={status?.session?.id?.slice(0, 12) ?? "—"} mono />
              <Row label="Drone ID" value={status?.session?.drone_id ?? "—"} mono />
              <Row
                label="Started"
                value={status?.session?.start_time ? new Date(status.session.start_time).toLocaleString() : "—"}
              />
              <Row
                label="Status"
                value={status?.session?.status ?? "idle"}
              />
            </div>
          )}
          <div className="mt-5 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700">
            <TriangleAlert className="mr-1.5 inline h-3.5 w-3.5" />
            {status?.simulation_label ?? "SIMULATED TELEMETRY"} — this is not physical drone data.
          </div>
        </div>

        {/* Telemetry */}
        <div className="card p-6 lg:col-span-2">
          <h2 className="font-display text-xl font-semibold">Live telemetry</h2>
          {t ? (
            <>
              <div className="mt-5 grid grid-cols-2 gap-4 sm:grid-cols-3">
                <Metric icon={Battery} label="Battery" value={`${t.battery}%`} tone={t.battery < 20 ? "danger" : "ok"} />
                <Metric icon={Mountain} label="Altitude" value={`${t.altitude} m`} />
                <Metric icon={Gauge} label="Speed" value={`${t.speed} m/s`} />
                <Metric icon={Compass} label="Heading" value={`${t.heading}°`} />
                <Metric icon={MapPin} label="Zone" value={t.zone} />
                <Metric
                  icon={Radar}
                  label="Position"
                  value={`${t.latitude.toFixed(4)}, ${t.longitude.toFixed(4)}`}
                  small
                />
              </div>
              <div className="mt-5 flex flex-wrap items-center gap-2 text-xs">
                <Badge tone="success">
                  <CircleCheck className="h-3.5 w-3.5" /> Telemetry validated
                </Badge>
                <Badge tone="neutral">Flight: {t.flight_status}</Badge>
                <Badge tone="info">{new Date(t.timestamp).toLocaleTimeString()} UTC</Badge>
              </div>
            </>
          ) : (
            <div className="mt-6">
              <LoadingState label={active ? "Waiting for telemetry…" : "No telemetry yet — start a session"} />
            </div>
          )}

          {validationNotes.length > 0 && (
            <div className="mt-5 rounded-lg border border-red-100 bg-red-50 px-3 py-2 text-xs text-red-700">
              {validationNotes.map((n) => (
                <div key={n}>⚠ {n}</div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function Row({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex items-center justify-between border-b border-line/70 pb-2">
      <span className="text-ink-500">{label}</span>
      <span className={`font-medium text-ink-900 ${mono ? "font-mono text-xs" : ""}`}>{value}</span>
    </div>
  );
}

function Metric({
  icon: Icon,
  label,
  value,
  tone = "ok",
  small,
}: {
  icon: React.ElementType;
  label: string;
  value: string;
  tone?: "ok" | "danger";
  small?: boolean;
}) {
  return (
    <div className="rounded-xl border border-line bg-canvas/50 p-4">
      <div className="flex items-center gap-2 text-ink-400">
        <Icon className="h-4 w-4" />
        <span className="text-xs font-medium">{label}</span>
      </div>
      <p
        className={`mt-2 font-display font-semibold ${small ? "text-xs" : "text-xl"} ${
          tone === "danger" ? "text-danger" : "text-ink-900"
        }`}
      >
        {value}
      </p>
    </div>
  );
}
