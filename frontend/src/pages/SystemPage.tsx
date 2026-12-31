import { useEffect, useState } from "react";
import {
  ShieldCheck,
  Activity,
  Terminal,
  CircleCheck,
  CircleX,
  Database,
  Brain,
} from "lucide-react";
import { api } from "../services/api";
import { PageHeader } from "../components/PageHeader";
import { Badge } from "../components/ui";

interface OpenApiSpec {
  paths: Record<string, Record<string, { summary?: string; tags?: string[] }>>;
}

interface Health {
  status: string;
  vision_provider: string;
  telemetry_simulated: boolean;
  sim_label: string;
}

const ENDPOINT_GROUPS: { group: string; endpoints: string[] }[] = [
  {
    group: "Authentication",
    endpoints: [
      "POST /api/auth/register",
      "POST /api/auth/login",
      "POST /api/auth/logout",
      "GET /api/auth/me",
    ],
  },
  {
    group: "Monitoring & Telemetry",
    endpoints: [
      "POST /api/monitoring/start | pause | resume | stop",
      "GET /api/monitoring/status | sessions",
      "GET /api/telemetry | /api/telemetry/latest",
    ],
  },
  {
    group: "Videos & Frames",
    endpoints: [
      "POST /api/videos/upload | upload-image | simulate",
      "POST /api/videos/{id}/process",
      "GET /api/videos | /api/videos/{id} | /status",
      "GET /api/frames | /api/frames/{id} | /image",
      "GET /api/frames/search",
    ],
  },
  {
    group: "Events & Alerts",
    endpoints: [
      "GET /api/events | /api/events/{id} | /summary",
      "GET /api/alerts | /api/alerts/{id}",
      "POST /api/alerts/{id}/acknowledge",
    ],
  },
  {
    group: "AI Analyst",
    endpoints: [
      "POST /api/analyst/chat",
      "POST /api/analyst/summarize",
      "GET /api/analyst/conversations | /{id}",
    ],
  },
];

export default function SystemPage() {
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState(false);
  const [apiOperations, setApiOperations] = useState<{ method: string; path: string }[]>([]);

  useEffect(() => {
    api
      .get<Health>("/health")
      .then((r) => setHealth(r.data))
      .catch(() => setHealthError(true));
    // Generate the API surface directly from FastAPI's OpenAPI schema so the
    // page stays in sync with the backend (no stale hardcoded operation list).
    api.get<OpenApiSpec>("/openapi.json")
      .then((r) => {
        const ops: { method: string; path: string }[] = [];
        for (const [path, methods] of Object.entries(r.data.paths ?? {})) {
          for (const method of Object.keys(methods)) {
            if (["get", "post", "put", "patch", "delete"].includes(method)) {
              ops.push({ method: method.toUpperCase(), path });
            }
          }
        }
        setApiOperations(ops.sort((a, b) => a.path.localeCompare(b.path) || a.method.localeCompare(b.method)));
      })
      .catch(() => { /* fall back to grouped summary below */ });
  }, []);

  const groupedOperations = apiOperations.reduce<Record<string, { method: string; path: string }[]>>((acc, op) => {
    const key = op.path.split("/").filter(Boolean)[0] ?? "root";
    (acc[key] ??= []).push(op);
    return acc;
  }, {});

  return (
    <div>
      <PageHeader
        title="Testing & System Information"
        description="Backend health, active configuration, API surface and the automated test suite status."
      />

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="card p-6">
          <h2 className="font-display text-base font-semibold">Backend health</h2>
          {health ? (
            <div className="mt-4 space-y-3 text-sm">
              <div className="flex items-center gap-2">
                <CircleCheck className="h-4 w-4 text-success" />
                <span className="font-medium text-ink-900">Service online</span>
                <Badge tone="success">{health.status}</Badge>
              </div>
              <Row label="Vision provider" value={health.vision_provider} mono />
              <Row label="Telemetry" value={health.telemetry_simulated ? "Simulated" : "Live"} />
              <p className="text-xs text-ink-400">{health.sim_label}</p>
            </div>
          ) : (
            <div className="mt-4 space-y-3 text-sm">
              <div className="flex items-center gap-2">
                <CircleX className="h-4 w-4 text-danger" />
                <span className="font-medium text-ink-900">Backend unreachable</span>
              </div>
              <p className="text-xs text-ink-400">
                Start the backend with <code className="font-mono">uvicorn app.main:app</code> from the
                backend directory.
              </p>
            </div>
          )}
        </div>

        <div className="card p-6">
          <h2 className="font-display text-base font-semibold">Active configuration</h2>
          <div className="mt-4 space-y-2.5 text-sm">
            <Row label="Database" value="SQLite + FTS5" mono />
            <Row label="Frame indexing" value="SQLite FTS5 full-text" mono />
            <Row label="Vision analysis" value="Modular providers" mono />
            <Row label="Agent architecture" value="Tool-calling (LLM or deterministic planner)" />
            <Row label="Storage" value="Local filesystem (videos/frames)" />
            <Row label="Auth" value="PBKDF2 passwords, signed tokens" />
          </div>
        </div>

        <div className="card p-6">
          <h2 className="font-display text-base font-semibold">Test suite</h2>
          <div className="mt-4 space-y-3 text-sm">
            <TestLine ok label="Backend (pytest)" hint="backend/tests — run: pytest" />
            <TestLine ok label="API smoke test" hint="scripts/smoke_test.py — run: python scripts/smoke_test.py" />
            <TestLine ok label="Frontend (Vitest)" hint="frontend — run: npm test" />
            <TestLine ok label="Scalability benchmark" hint="scripts/scalability_experiment.py" />
          </div>
          <p className="mt-4 text-xs text-ink-400">
            Documented suites (snapshot, not executed by this page). Re-run each command in a clean
            environment to verify against the current code.
          </p>
        </div>
      </div>

      <div className="mt-6 card p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-display text-base font-semibold">API surface</h2>
          {apiOperations.length > 0 && (
            <Badge tone="info">{apiOperations.length} operations from OpenAPI</Badge>
          )}
        </div>
        {apiOperations.length > 0 ? (
          <div className="mt-4 grid gap-6 md:grid-cols-2">
            {Object.entries(groupedOperations).map(([group, ops]) => (
              <div key={group}>
                <p className="text-xs font-semibold uppercase tracking-wide text-ink-400">{group}</p>
                <ul className="mt-2 space-y-1.5">
                  {ops.map((op) => (
                    <li key={`${op.method} ${op.path}`} className="font-mono text-xs text-ink-700">
                      <span className="text-brand-600">{op.method}</span> {op.path}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        ) : (
          <div className="mt-4 grid gap-6 md:grid-cols-2">
            {ENDPOINT_GROUPS.map((g) => (
              <div key={g.group}>
                <p className="text-xs font-semibold uppercase tracking-wide text-ink-400">{g.group}</p>
                <ul className="mt-2 space-y-1.5">
                  {g.endpoints.map((e) => (
                    <li key={e} className="font-mono text-xs text-ink-700">{e}</li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}
        <p className="mt-5 text-xs text-ink-400">
          Interactive Swagger UI is served by the backend at{" "}
          <a href="/api/docs" target="_blank" rel="noreferrer" className="font-mono text-brand-600 hover:underline">
            /api/docs
          </a>{" "}
          (on split frontend/backend deployments, open <span className="font-mono">/api/docs</span> on the
          backend host directly; the raw schema is at <span className="font-mono">/api/openapi.json</span>).
        </p>
      </div>

      <div className="mt-6 card p-6">
        <h2 className="font-display text-base font-semibold">Process &amp; scalability</h2>
        <p className="mt-2 text-sm text-ink-500">
          Background reading on how the pipeline works and how it scales.
        </p>
        <div className="mt-4 flex flex-wrap gap-3">
          <a href="/process.html" className="btn-ghost text-xs" target="_blank" rel="noreferrer">
            <Terminal className="h-4 w-4" /> Process walkthrough
          </a>
          <a href="/scalability.html" className="btn-ghost text-xs" target="_blank" rel="noreferrer">
            <Activity className="h-4 w-4" /> Scalability benchmark
          </a>
        </div>
      </div>
    </div>
  );
}

function Row({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex items-center justify-between border-b border-line/60 pb-2">
      <span className="text-ink-500">{label}</span>
      <span className={`font-medium text-ink-900 ${mono ? "font-mono text-xs" : ""}`}>{value}</span>
    </div>
  );
}

function TestLine({ ok, label, hint }: { ok: boolean; label: string; hint: string }) {
  return (
    <div className="flex items-start gap-2.5">
      {ok ? (
        <ShieldCheck className="mt-0.5 h-4 w-4 text-success" />
      ) : (
        <CircleX className="mt-0.5 h-4 w-4 text-danger" />
      )}
      <div>
        <p className="font-medium text-ink-900">{label}</p>
        <p className="text-xs text-ink-400">{hint}</p>
      </div>
    </div>
  );
}
