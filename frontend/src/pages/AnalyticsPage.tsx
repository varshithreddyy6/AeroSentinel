import { Pie, PieChart, Cell, ResponsiveContainer, Tooltip } from "recharts";
import { Radar, Video, Images, Bell, ScanSearch, Activity } from "lucide-react";
import { api } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import { PageHeader } from "../components/PageHeader";
import { Badge, EmptyState, ErrorBanner, LoadingState, severityTone } from "../components/ui";
import type { DashboardSummary } from "../types/api";
import { formatLocalTime } from "../utils/dates";

const PIE_COLORS = ["#1D4ED8", "#2B62E0", "#5285F5", "#85ADFF", "#B6CFFF", "#16A34A", "#D97706"];

export default function AnalyticsPage() {
  const { data, loading, error, refetch } = useAsync<DashboardSummary>(
    () => api.get("/dashboard/summary").then((r) => r.data),
    []
  );

  const pieData = data
    ? Object.entries(data.object_type_counts).map(([name, value]) => ({ name, value }))
    : [];

  return (
    <div>
      <PageHeader
        title="System Analytics"
        description="Aggregate statistics across monitoring sessions, processed media, indexed frames, events and alerts."
        actions={
          <button className="btn-ghost" onClick={refetch}>
            Refresh
          </button>
        }
      />

      {loading ? (
        <LoadingState label="Loading analytics…" />
      ) : error ? (
        <div className="mb-4"><ErrorBanner message={error} onDismiss={refetch} /></div>
      ) : !data ? (
        <EmptyState title="No data yet" />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <Stat icon={Radar} label="Sessions" value={data.total_sessions} sub={`${data.active_sessions} active`} />
            <Stat icon={Video} label="Videos" value={data.total_videos} />
            <Stat icon={Images} label="Indexed frames" value={data.total_frames} />
            <Stat icon={ScanSearch} label="Objects detected" value={data.total_objects} />
          </div>
          <div className="mt-4 grid grid-cols-2 gap-4 lg:grid-cols-4">
            <Stat icon={ScanSearch} label="Events" value={data.total_events} />
            <Stat icon={Bell} label="Alerts" value={data.total_alerts} sub={`${data.unacknowledged_alerts} open`} tone={data.unacknowledged_alerts > 0 ? "danger" : undefined} />
            <Stat icon={Activity} label="Active sessions" value={data.active_sessions} />
            <Stat icon={Radar} label="Object types" value={Object.keys(data.object_type_counts).length} />
          </div>

          <div className="mt-6 grid gap-6 lg:grid-cols-3">
            <div className="card p-6 lg:col-span-1">
              <h2 className="font-display text-base font-semibold">Object distribution</h2>
              {pieData.length === 0 ? (
                <p className="mt-4 text-sm text-ink-400">No objects detected yet.</p>
              ) : (
                <div className="mt-4 h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={pieData}
                        dataKey="value"
                        nameKey="name"
                        innerRadius={45}
                        outerRadius={75}
                        paddingAngle={2}
                      >
                        {pieData.map((_, i) => (
                          <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                        ))}
                      </Pie>
                      <Tooltip contentStyle={{ fontSize: 12, borderRadius: 10, border: "1px solid #E4E9F2" }} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              )}
              <div className="mt-2 flex flex-wrap gap-2">
                {pieData.map((p, i) => (
                  <span key={p.name} className="flex items-center gap-1.5 text-xs text-ink-500">
                    <span className="h-2.5 w-2.5 rounded-full" style={{ background: PIE_COLORS[i % PIE_COLORS.length] }} />
                    {p.name} ({p.value})
                  </span>
                ))}
              </div>
            </div>

            <div className="card p-6 lg:col-span-2">
              <h2 className="font-display text-base font-semibold">Recent alerts</h2>
              {data.recent_alerts.length === 0 ? (
                <p className="mt-4 text-sm text-ink-400">No alerts generated yet.</p>
              ) : (
                <ul className="mt-4 space-y-2">
                  {data.recent_alerts.map((a) => (
                    <li key={a.id} className="flex items-center justify-between rounded-lg border border-line px-3 py-2">
                      <span className="text-sm text-ink-700">{a.message.slice(0, 90)}</span>
                      <span className="flex items-center gap-2">
                        <Badge tone={severityTone(a.severity)}>{a.severity}</Badge>
                        <span className="text-xs text-ink-400">{formatLocalTime(a.created_at)}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          <div className="mt-6 card p-6">
            <div className="flex items-center justify-between gap-2">
              <h2 className="font-display text-base font-semibold">Sessions</h2>
              <span className="text-xs text-ink-400">
                Showing {data.session_summaries.length} of {data.total_sessions}
              </span>
            </div>
            {data.session_summaries.length === 0 ? (
              <p className="mt-3 text-sm text-ink-400">No sessions yet.</p>
            ) : (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="text-ink-400">
                    <tr>
                      <th className="px-3 py-2 font-medium">Session</th>
                      <th className="px-3 py-2 font-medium">Status</th>
                      <th className="px-3 py-2 font-medium">Frames</th>
                      <th className="px-3 py-2 font-medium">Alerts</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.session_summaries.map((s) => (
                      <tr key={s.session_id} className="border-t border-line/60">
                        <td className="px-3 py-2 font-medium text-ink-900">{s.name}</td>
                        <td className="px-3 py-2 text-ink-500">{s.status}</td>
                        <td className="px-3 py-2 text-ink-700">{s.frames}</td>
                        <td className="px-3 py-2 text-ink-700">{s.alerts}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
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
  sub,
  tone,
}: {
  icon: React.ElementType;
  label: string;
  value: number;
  sub?: string;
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
      {sub && <p className="mt-0.5 text-xs text-ink-400">{sub}</p>}
    </div>
  );
}
