import { useState } from "react";
import {
  FlaskConical,
  CheckCircle2,
  Car,
  PersonStanding,
  ShieldAlert,
  Plane,
  CarFront,
  ArrowRight,
} from "lucide-react";
import { api, errorMessage } from "../services/api";
import { useAsync } from "../hooks/useAsync";
import { PageHeader } from "../components/PageHeader";
import { Badge, ErrorBanner } from "../components/ui";
import type { MonitoringSession } from "../types/api";

interface ScenarioDef {
  key: string;
  name: string;
  icon: React.ElementType;
  description: string;
  expected: string;
  alert: boolean;
}

const SCENARIOS: ScenarioDef[] = [
  {
    key: "normal_activity",
    name: "Scenario A — Normal property activity",
    icon: CheckCircle2,
    description:
      "A vehicle enters the property and a person walks through a monitored area. No security alert is generated.",
    expected: "Frames indexed, vehicle/person observations recorded, zero alerts.",
    alert: false,
  },
  {
    key: "repeated_vehicle",
    name: "Scenario B — Repeated vehicle entry",
    icon: Car,
    description:
      "A blue pickup truck is observed near the main gate, appears again later, and the system correlates the observations into a probable repeated-entry event.",
    expected: "Repeated-vehicle event + alert, labelled probable (not confirmed).",
    alert: true,
  },
  {
    key: "midnight_loitering",
    name: "Scenario C — Midnight loitering",
    icon: PersonStanding,
    description:
      "A person appears near the main gate and remains across multiple observations, exceeding the loitering threshold.",
    expected: "One correlated loitering event (not three incidents) + high-severity alert.",
    alert: true,
  },
  {
    key: "drone_safety",
    name: "Scenario D — Drone safety",
    icon: Plane,
    description:
      "Simulated telemetry shows the drone battery dropping below the configured threshold, generating a drone safety alert.",
    expected: "Low-battery safety event + alert from actual telemetry evaluation.",
    alert: true,
  },
  {
    key: "restricted_zone",
    name: "Scenario E — Restricted-zone activity",
    icon: ShieldAlert,
    description:
      "An object is detected inside a configured restricted area (garage) and the event is recorded with an alert.",
    expected: "Restricted-zone event + high-severity alert with evidence.",
    alert: true,
  },
];

export default function DemoScenariosPage() {
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [results, setResults] = useState<Record<string, string>>({});
  const [targetSessionId, setTargetSessionId] = useState("");
  const [error, setError] = useState<string | null>(null);

  // NEW-09 fix: surface loading/error from useAsync instead of only reading
  // sessions.data (an outage should not look like "no sessions available").
  const { data: sessions, loading: sessionsLoading, error: sessionsError } = useAsync<MonitoringSession[]>(
    () => api.get<MonitoringSession[]>("/monitoring/sessions").then((r) => r.data),
    []
  );

  const run = async (key: string) => {
    setBusyKey(key);
    setError(null);
    try {
      const res = await api.post("/videos/simulate", {
        scenario: key,
        ...(targetSessionId ? { session_id: targetSessionId } : {}),
      });
      setResults((prev) => ({
        ...prev,
        [key]: `Loaded ${res.data.frames_created} simulated frame(s) into session ${res.data.session_id.slice(0, 8)}. ${res.data.label}`,
      }));
    } catch (e) {
      setError(errorMessage(e, "Failed to load scenario"));
    } finally {
      setBusyKey(null);
    }
  };

  return (
    <div>
      <PageHeader
        title="Demo Scenarios"
        description="Deterministic, reproducible scenarios that exercise the full pipeline without a physical drone. Simulated observations are clearly labelled as such."
      />

      {error && <div className="mb-4"><ErrorBanner message={error} onDismiss={() => setError(null)} /></div>}
      {sessionsError && <div className="mb-4"><ErrorBanner message={sessionsError} /></div>}

      <div className="card mb-5 p-5">
        <label htmlFor="scenario-session-select" className="block text-sm font-medium text-ink-700">
          Target monitoring session <span className="font-normal text-ink-400">(optional)</span>
        </label>
        <select
          id="scenario-session-select"
          className="input mt-2 max-w-2xl"
          value={targetSessionId}
          onChange={(e) => setTargetSessionId(e.target.value)}
          disabled={sessionsLoading}
        >
          <option value="">Create a separate simulated session</option>
          {(sessions ?? []).map((session) => (
            <option key={session.id} value={session.id}>
              {session.name} ({session.status})
            </option>
          ))}
        </select>
        <p className="mt-1.5 text-xs text-ink-400">
          Reuse a session to combine scenario frames with its video, telemetry, events, and analyst context.
        </p>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        {SCENARIOS.map((s) => (
          <div key={s.key} className="card flex flex-col p-6">
            <div className="flex items-start justify-between">
              <div className="flex items-center gap-3">
                <span
                  className={`flex h-11 w-11 items-center justify-center rounded-xl ${
                    s.alert ? "bg-red-50 text-danger" : "bg-green-50 text-success"
                  }`}
                >
                  <s.icon className="h-5 w-5" />
                </span>
                <h3 className="font-display text-base font-semibold text-ink-900">{s.name}</h3>
              </div>
              {s.alert ? (
                <Badge tone="danger">Raises alert</Badge>
              ) : (
                <Badge tone="success">No alert</Badge>
              )}
            </div>
            <p className="mt-3 flex-1 text-sm leading-relaxed text-ink-500">{s.description}</p>
            <div className="mt-4 rounded-lg bg-canvas px-3 py-2 text-xs text-ink-500">
              <span className="font-medium text-ink-700">Expected outcome:</span> {s.expected}
            </div>
            <div className="mt-4">
              {results[s.key] ? (
                <div className="flex items-center justify-between gap-3 rounded-lg border border-green-100 bg-green-50 px-3 py-2 text-xs text-green-700">
                  <span className="flex items-center gap-1.5">
                    <CheckCircle2 className="inline h-3.5 w-3.5" />
                    {results[s.key]}
                  </span>
                  {/* UX-10 fix: allow rerunning without a page reload */}
                  <button
                    className="btn-ghost px-2 py-1 text-xs"
                    disabled={busyKey === s.key}
                    onClick={() => run(s.key)}
                  >
                    <FlaskConical className="h-3.5 w-3.5" />
                    Run again
                  </button>
                </div>
              ) : (
                <button
                  className="btn-primary w-full text-xs"
                  disabled={busyKey === s.key}
                  onClick={() => run(s.key)}
                >
                  <FlaskConical className="h-4 w-4" />
                  {busyKey === s.key ? "Loading scenario…" : "Load scenario"}
                </button>
              )}
            </div>
          </div>
        ))}
      </div>

      <div className="mt-6 flex items-start gap-3 rounded-xl border border-line bg-white p-5 text-sm text-ink-500">
        <CarFront className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />
        <p>
          After loading a scenario, use <strong>Event Detection</strong>, <strong>Security Alerts</strong>,{" "}
          <strong>Frame Explorer</strong> and the <strong>AI Security Analyst</strong> to inspect the
          generated evidence. {sessions?.length ? `${sessions.length} session(s) available.` : ""}
        </p>
      </div>
    </div>
  );
}
