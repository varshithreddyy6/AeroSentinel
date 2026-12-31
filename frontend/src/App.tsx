import { Suspense, lazy } from "react";
import { Route, Routes } from "react-router-dom";
import { AppHeader } from "./layouts/AppHeader";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { LoadingState } from "./components/ui";
import LandingPage from "./pages/LandingPage";
import SignInPage from "./pages/SignInPage";
import NotFoundPage from "./pages/NotFoundPage";

// Route-level code splitting: the landing/sign-in shell stays in the initial
// chunk while each workspace (and its chart/MJPEG dependencies) loads on demand.
const FeaturesPage = lazy(() => import("./pages/FeaturesPage"));
const MonitoringPage = lazy(() => import("./pages/MonitoringPage"));
const MissionControlPage = lazy(() => import("./pages/MissionControlPage"));
const LiveOperationsPage = lazy(() => import("./pages/LiveOperationsPage"));
const VideoAnalysisPage = lazy(() => import("./pages/VideoAnalysisPage"));
const TelemetryPage = lazy(() => import("./pages/TelemetryPage"));
const EventsPage = lazy(() => import("./pages/EventsPage"));
const EventSummariesPage = lazy(() => import("./pages/EventSummariesPage"));
const AlertsPage = lazy(() => import("./pages/AlertsPage"));
const FrameExplorerPage = lazy(() => import("./pages/FrameExplorerPage"));
const AnalystPage = lazy(() => import("./pages/AnalystPage"));
const SummariesPage = lazy(() => import("./pages/SummariesPage"));
const DemoScenariosPage = lazy(() => import("./pages/DemoScenariosPage"));
const AnalyticsPage = lazy(() => import("./pages/AnalyticsPage"));
const SystemPage = lazy(() => import("./pages/SystemPage"));

const WORKSPACE_ROUTES: { path: string; Page: React.ComponentType }[] = [
  { path: "/features", Page: FeaturesPage },
  { path: "/monitoring", Page: MonitoringPage },
  { path: "/mission-control", Page: MissionControlPage },
  { path: "/live-operations", Page: LiveOperationsPage },
  { path: "/video-analysis", Page: VideoAnalysisPage },
  { path: "/telemetry", Page: TelemetryPage },
  { path: "/events", Page: EventsPage },
  { path: "/event-summaries", Page: EventSummariesPage },
  { path: "/alerts", Page: AlertsPage },
  { path: "/frames", Page: FrameExplorerPage },
  { path: "/analyst", Page: AnalystPage },
  { path: "/summaries", Page: SummariesPage },
  { path: "/demo-scenarios", Page: DemoScenariosPage },
  { path: "/analytics", Page: AnalyticsPage },
  { path: "/system", Page: SystemPage },
];

function Workspace({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-canvas">
      <AppHeader />
      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">{children}</main>
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/signin" element={<SignInPage />} />
      {WORKSPACE_ROUTES.map(({ path, Page }) => (
        <Route
          key={path}
          path={path}
          element={
            <ProtectedRoute>
              <Workspace>
                <Suspense fallback={<LoadingState label="Loading workspace…" />}>
                  <Page />
                </Suspense>
              </Workspace>
            </ProtectedRoute>
          }
        />
      ))}
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
