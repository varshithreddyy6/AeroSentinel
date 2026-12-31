import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { LogOut, Radar, Menu, X, Trash2 } from "lucide-react";
import { useAuth } from "../contexts/AuthContext";
import {
  api,
  errorMessage,
  BACKEND_WARMING_EVENT,
  BACKEND_READY_EVENT,
} from "../services/api";
import { ErrorBanner, Modal } from "../components/ui";

export const BRAND_NAME = "AeroSentinel";

/**
 * Consistent top navigation for authenticated pages.
 * Contains only identity, monitoring status and logout - NOT the feature list
 * (per the required navigation structure).
 *
 * The monitoring status pill reflects the real backend state by polling
 * /monitoring/status, so it stays accurate across the whole app.
 */
export function AppHeader() {
  const { logout, deleteAccount } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [monitoringState, setMonitoringState] = useState<
    { active: boolean; sessionStatus: string | null }
  >({ active: false, sessionStatus: null });
  const [mobileOpen, setMobileOpen] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [backendWarming, setBackendWarming] = useState(false);

  // Surface cold-start retries initiated by the API client (Issue 8).
  useEffect(() => {
    const warm = () => setBackendWarming(true);
    const ready = () => setBackendWarming(false);
    window.addEventListener(BACKEND_WARMING_EVENT, warm);
    window.addEventListener(BACKEND_READY_EVENT, ready);
    return () => {
      window.removeEventListener(BACKEND_WARMING_EVENT, warm);
      window.removeEventListener(BACKEND_READY_EVENT, ready);
    };
  }, []);

  // Poll backend monitoring status so the header pill reflects real state.
  // NEW-07 fix: consume session status separately so a paused session shows
  // "Paused" instead of "No active session".
  useEffect(() => {
    let timer: ReturnType<typeof setInterval> | undefined;
    const refresh = async () => {
      try {
        const res = await api.get<{ active: boolean; session: { status: string } | null }>(
          "/monitoring/status"
        );
        setMonitoringState({
          active: Boolean(res.data.active),
          sessionStatus: res.data.session?.status ?? null,
        });
      } catch {
        // Auth not ready yet or request in flight - keep last known state.
      }
    };
    refresh();
    // Poll faster than the 2s monitoring page refresh so pause/stop states
    // settle promptly in the header instead of showing stale "active".
    timer = setInterval(refresh, 1200);
    return () => {
      if (timer) clearInterval(timer);
    };
  }, []);

  const pageTitle = (() => {
    const map: Record<string, string> = {
      "/features": "Features",
      "/mission-control": "Mission Control",
      "/live-operations": "Live Operations",
      "/monitoring": "Live Drone Monitoring",
      "/video-analysis": "Video Analysis",
      "/telemetry": "Telemetry Monitoring",
      "/events": "Event Detection & Activity Logs",
      "/event-summaries": "Contextual Event Summaries",
      "/alerts": "Security Alerts",
      "/frames": "Frame Explorer & Search",
      "/analyst": "AI Security Analyst",
      "/summaries": "Video Summarization",
      "/demo-scenarios": "Demo Scenarios",
      "/analytics": "System Analytics",
      "/system": "Testing & System Information",
    };
    return map[location.pathname] ?? "Drone Security Analyst";
  })();

  const handleDelete = async () => {
    setDeleting(true);
    setDeleteError(null);
    try {
      await deleteAccount();
      navigate("/signin", { replace: true });
    } catch (e) {
      setDeleteError(errorMessage(e, "Failed to delete account"));
      setDeleting(false);
    }
  };

  return (
    <header className="sticky top-0 z-40 border-b border-line bg-white/90 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-page items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
        <div className="flex items-center gap-3">
          <Logo />
          <div className="hidden sm:block">
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-brand-600">
              {BRAND_NAME}
            </p>
            <p className="text-sm font-semibold text-ink-900">{pageTitle}</p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {backendWarming && (
            <span className="hidden items-center gap-2 rounded-full bg-amber-50 px-3 py-1 text-xs font-medium text-amber-700 md:inline-flex">
              <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-warning" />
              Backend waking up…
            </span>
          )}
          <span
            className={`hidden items-center gap-2 rounded-full px-3 py-1 text-xs font-medium md:inline-flex ${
              monitoringState.active
                ? "bg-green-50 text-green-700"
                : monitoringState.sessionStatus === "paused"
                ? "bg-amber-50 text-amber-700"
                : "bg-ink-200/30 text-ink-500"
            }`}
          >
            <span
              className={`inline-block h-2 w-2 rounded-full ${
                monitoringState.active
                  ? "animate-pulse bg-success"
                  : monitoringState.sessionStatus === "paused"
                  ? "bg-warning"
                  : "bg-ink-300"
              }`}
            />
            {monitoringState.active
              ? "Monitoring active (simulated)"
              : monitoringState.sessionStatus === "paused"
              ? "Session paused"
              : "No active session"}
          </span>

          <button
            onClick={logout}
            className="btn-ghost px-3 py-2 text-xs"
            title="Log out"
          >
            <LogOut className="h-4 w-4" />
            <span className="hidden sm:inline">Log out</span>
          </button>
          <button
            onClick={() => setConfirmDelete(true)}
            className="btn-ghost px-3 py-2 text-xs text-danger hover:bg-red-50"
            title="Delete account and data"
          >
            <Trash2 className="h-4 w-4" />
            <span className="hidden sm:inline">Delete account</span>
          </button>
          <button
            className="btn-ghost p-2 md:hidden"
            onClick={() => setMobileOpen((v) => !v)}
            aria-label="Menu"
          >
            {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>
      <Modal
        open={confirmDelete}
        title="Delete account?"
        onClose={() => {
          if (!deleting) {
            setConfirmDelete(false);
            setDeleteError(null);
          }
        }}
      >
        <p className="text-sm text-ink-500">
          This permanently deletes your account and all associated data —
          sessions, videos, frames, events, alerts and conversations. This
          cannot be undone.
        </p>
        {deleteError && (
          <div className="mt-3">
            <ErrorBanner message={deleteError} onDismiss={() => setDeleteError(null)} />
          </div>
        )}
        <div className="mt-5 flex justify-end gap-2">
          <button
            onClick={() => {
              setConfirmDelete(false);
              setDeleteError(null);
            }}
            className="btn-ghost"
            disabled={deleting}
          >
            Cancel
          </button>
          <button
            onClick={handleDelete}
            className="btn-danger"
            disabled={deleting}
          >
            {deleting ? "Deleting…" : "Delete permanently"}
          </button>
        </div>
      </Modal>
      {mobileOpen && (
        <div className="border-t border-line bg-white px-4 py-3 text-sm sm:hidden">
          <p className="text-ink-500">Signed-in operator</p>
          <Link to="/features" className="mt-2 inline-block font-medium text-brand-600">
            Back to Features
          </Link>
        </div>
      )}
    </header>
  );
}

export function Logo({ compact = false }: { compact?: boolean }) {
  // Decorative mark: adjacent BrandName supplies the accessible name, so no
  // sr-only brand text here (prevents "AeroSentinelAeroSentinel" for SR users).
  void compact;
  return (
    <span aria-hidden="true" className="flex h-9 w-9 items-center justify-center rounded-xl bg-navy-900 shadow-card">
      <Radar className="h-5 w-5 text-brand-300" />
    </span>
  );
}

export function BrandName({ light = false }: { light?: boolean }) {
  return (
    <span
      className={`font-display text-xl font-semibold tracking-tight ${
        light ? "text-white" : "text-ink-900"
      }`}
    >
      {BRAND_NAME}
    </span>
  );
}
