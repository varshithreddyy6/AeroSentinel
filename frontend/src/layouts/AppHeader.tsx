import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { LogOut, Radar, Menu, X } from "lucide-react";
import { useAuth } from "../contexts/AuthContext";
import { api } from "../services/api";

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
  const { user, logout } = useAuth();
  const location = useLocation();
  const [monitoringActive, setMonitoringActive] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  // Poll backend monitoring status so the header pill reflects real state.
  useEffect(() => {
    let active = false;
    let timer: ReturnType<typeof setInterval> | undefined;
    const refresh = async () => {
      try {
        const res = await api.get<{ active: boolean }>("/monitoring/status");
        setMonitoringActive(Boolean(res.data.active));
      } catch {
        // Auth not ready yet or request in flight - keep last known state.
      }
    };
    refresh();
    timer = setInterval(refresh, 5000);
    return () => {
      active = true;
      if (timer) clearInterval(timer);
    };
  }, []);

  const pageTitle = (() => {
    const map: Record<string, string> = {
      "/features": "Features",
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
          <span
            className={`hidden items-center gap-2 rounded-full px-3 py-1 text-xs font-medium md:inline-flex ${
              monitoringActive
                ? "bg-green-50 text-green-700"
                : "bg-ink-200/30 text-ink-500"
            }`}
          >
            <span
              className={`inline-block h-2 w-2 rounded-full ${
                monitoringActive ? "animate-pulse bg-success" : "bg-ink-300"
              }`}
            />
            {monitoringActive ? "Monitoring active (simulated)" : "No active session"}
          </span>

          <div className="hidden items-center gap-2 text-sm text-ink-500 sm:flex">
            <span className="max-w-[180px] truncate">{user?.email}</span>
          </div>
          <button
            onClick={logout}
            className="btn-ghost px-3 py-2 text-xs"
            title="Log out"
          >
            <LogOut className="h-4 w-4" />
            <span className="hidden sm:inline">Log out</span>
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
      {mobileOpen && (
        <div className="border-t border-line bg-white px-4 py-3 text-sm sm:hidden">
          <p className="text-ink-500">{user?.email}</p>
          <Link to="/features" className="mt-2 inline-block font-medium text-brand-600">
            Back to Features
          </Link>
        </div>
      )}
    </header>
  );
}

export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-navy-900 shadow-card">
      <Radar className="h-5 w-5 text-brand-300" />
      {!compact && <span className="sr-only">{BRAND_NAME}</span>}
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
