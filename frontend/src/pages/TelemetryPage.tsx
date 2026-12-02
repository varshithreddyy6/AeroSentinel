import { useEffect, useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Activity, MapPin, Mountain, Battery, Gauge } from "lucide-react";
import { api, errorMessage } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import { PageHeader } from "../components/PageHeader";
import { Badge, EmptyState, ErrorBanner, LoadingState } from "../components/ui";
import type { MonitoringSession } from "../types/api";

interface TelemetryRow {
  id: string;
  session_id: string;
  timestamp: string;
  latitude: number;
  longitude: number;
  zone: string;
  altitude: number;
  speed: number;
  heading: number;
  battery: number;
  flight_status: string;
  is_simulated: boolean;
}

export default function TelemetryPage() {
  const [sessions, setSessions] = useState<MonitoringSession[]>([]);
  const [sessionId, setSessionId] = useState("");

  const { data, loading, error, refetch } = useAsync<TelemetryRow[]>(
    () => api.get("/telemetry", { params: { session_id: sessionId || undefined, limit: 200 } }).then((r) => r.data.results),
    [sessionId]
  );

  useEffect(() => {
    api
      .get<MonitoringSession[]>("/monitoring/sessions")
      .then((r) => {
        setSessions(r.data);
        if (r.data.length && !sessionId) setSessionId(r.data[0].id);
      })
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const chartData = useMemo(
    () =>
      (data ?? [])
        .slice()
        .reverse()
        .map((t) => ({
          time: new Date(t.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
          altitude: t.altitude,
          battery: t.battery,
          speed: t.speed,
        })),
    [data]
  );

  const latest = data?.[0] ?? null;

  return (
    <div>
      <PageHeader
        title="Telemetry Monitoring"
        description="Validated drone telemetry records: position, zone, altitude, speed, heading and battery. All data in this deployment is SIMULATED."
        actions={
          <button className="btn-ghost" onClick={refetch}>
            Refresh
          </button>
        }
      />

      {error && <div className="mb-4"><ErrorBanner message={error} onDismiss={() => {}} /></div>}

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <label className="text-sm font-medium text-ink-700">Session</label>
        <select className="input w-auto" value={sessionId} onChange={(e) => setSessionId(e.target.value)}>
          <option value="">All sessions</option>
          {sessions.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
        <Badge tone="neutral"><Activity className="h-3.5 w-3.5" /> {data?.length ?? 0} records</Badge>
        <Badge tone="info">SIMULATED</Badge>
      </div>

      {loading ? (
        <LoadingState label="Loading telemetry…" />
      ) : !data || data.length === 0 ? (
        <EmptyState
          icon={<Activity className="h-8 w-8" />}
          title="No telemetry records"
          description="Start a monitoring session on the Live Drone Monitoring page to generate simulated telemetry."
        />
      ) : (
        <>
          {latest && (
            <div className="mb-6 grid grid-cols-2 gap-4 sm:grid-cols-4">
              <Stat icon={MapPin} label="Zone" value={latest.zone} />
              <Stat icon={Mountain} label="Altitude" value={`${latest.altitude} m`} />
              <Stat icon={Gauge} label="Speed" value={`${latest.speed} m/s`} />
              <Stat
                icon={Battery}
                label="Battery"
                value={`${latest.battery}%`}
                tone={latest.battery < 20 ? "danger" : undefined}
              />
            </div>
          )}

          <div className="grid gap-6 lg:grid-cols-2">
            <div className="card p-6">
              <h2 className="font-display text-base font-semibold">Altitude & battery over time</h2>
              <div className="mt-4 h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                    <defs>
                      <linearGradient id="alt" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#2B62E0" stopOpacity={0.4} />
                        <stop offset="95%" stopColor="#2B62E0" stopOpacity={0} />
                      </linearGradient>
                      <linearGradient id="bat" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#16A34A" stopOpacity={0.4} />
                        <stop offset="95%" stopColor="#16A34A" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E4E9F2" vertical={false} />
                    <XAxis dataKey="time" tick={{ fontSize: 10, fill: "#6B7280" }} minTickGap={40} />
                    <YAxis tick={{ fontSize: 10, fill: "#6B7280" }} />
                    <Tooltip contentStyle={{ fontSize: 12, borderRadius: 10, border: "1px solid #E4E9F2" }} />
                    <Area type="monotone" dataKey="altitude" name="Altitude (m)" stroke="#2B62E0" strokeWidth={2} fill="url(#alt)" />
                    <Area type="monotone" dataKey="battery" name="Battery (%)" stroke="#16A34A" strokeWidth={2} fill="url(#bat)" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card overflow-hidden">
              <h2 className="border-b border-line p-6 font-display text-base font-semibold">Record history</h2>
              <div className="max-h-80 overflow-auto">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 bg-canvas text-ink-400">
                    <tr>
                      <th className="px-4 py-2 font-medium">Time</th>
                      <th className="px-4 py-2 font-medium">Zone</th>
                      <th className="px-4 py-2 font-medium">Alt</th>
                      <th className="px-4 py-2 font-medium">Bat</th>
                      <th className="px-4 py-2 font-medium">Spd</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.map((t) => (
                      <tr key={t.id} className="border-t border-line/60">
                        <td className="px-4 py-2 font-mono text-ink-500">
                          {new Date(t.timestamp).toLocaleTimeString()}
                        </td>
                        <td className="px-4 py-2 text-ink-700">{t.zone}</td>
                        <td className="px-4 py-2 text-ink-700">{t.altitude}</td>
                        <td className={`px-4 py-2 ${t.battery < 20 ? "font-semibold text-danger" : "text-ink-700"}`}>
                          {t.battery}
                        </td>
                        <td className="px-4 py-2 text-ink-700">{t.speed}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function Stat({
  icon: Icon,
  label,
  value,
  tone,
}: {
  icon: React.ElementType;
  label: string;
  value: string;
  tone?: "danger";
}) {
  return (
    <div className="card p-5">
      <div className="flex items-center gap-2 text-ink-400">
        <Icon className="h-4 w-4" />
        <span className="text-xs font-medium">{label}</span>
      </div>
      <p className={`mt-2 font-display text-2xl font-semibold ${tone === "danger" ? "text-danger" : "text-ink-900"}`}>
        {value}
      </p>
    </div>
  );
}
