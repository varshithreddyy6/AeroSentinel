import { Route, Routes } from "react-router-dom";
import { AppHeader } from "./layouts/AppHeader";
import { ProtectedRoute } from "./components/ProtectedRoute";
import LandingPage from "./pages/LandingPage";
import SignInPage from "./pages/SignInPage";
import NotFoundPage from "./pages/NotFoundPage";
import FeaturesPage from "./pages/FeaturesPage";
import MonitoringPage from "./pages/MonitoringPage";
import MissionControlPage from "./pages/MissionControlPage";
import LiveOperationsPage from "./pages/LiveOperationsPage";
import VideoAnalysisPage from "./pages/VideoAnalysisPage";
import TelemetryPage from "./pages/TelemetryPage";
import EventsPage from "./pages/EventsPage";
import EventSummariesPage from "./pages/EventSummariesPage";
import AlertsPage from "./pages/AlertsPage";
import FrameExplorerPage from "./pages/FrameExplorerPage";
import AnalystPage from "./pages/AnalystPage";
import SummariesPage from "./pages/SummariesPage";
import DemoScenariosPage from "./pages/DemoScenariosPage";
import AnalyticsPage from "./pages/AnalyticsPage";
import SystemPage from "./pages/SystemPage";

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

      <Route
        path="/features"
        element={
          <ProtectedRoute>
            <Workspace>
              <FeaturesPage />
            </Workspace>
          </ProtectedRoute>
        }
      />
      <Route
        path="/monitoring"
        element={
          <ProtectedRoute>
            <Workspace>
              <MonitoringPage />
            </Workspace>
          </ProtectedRoute>
        }
      />
      <Route
        path="/mission-control"
        element={
          <ProtectedRoute>
            <Workspace>
              <MissionControlPage />
            </Workspace>
          </ProtectedRoute>
        }
      />
      <Route
        path="/live-operations"
        element={
          <ProtectedRoute>
            <Workspace>
              <LiveOperationsPage />
            </Workspace>
          </ProtectedRoute>
        }
      />
      <Route
        path="/video-analysis"
        element={
          <ProtectedRoute>
            <Workspace>
              <VideoAnalysisPage />
            </Workspace>
          </ProtectedRoute>
        }
      />
      <Route
        path="/telemetry"
        element={
          <ProtectedRoute>
            <Workspace>
              <TelemetryPage />
            </Workspace>
          </ProtectedRoute>
        }
      />
      <Route
        path="/events"
        element={
          <ProtectedRoute>
            <Workspace>
              <EventsPage />
            </Workspace>
          </ProtectedRoute>
        }
      />
      <Route
        path="/event-summaries"
        element={
          <ProtectedRoute>
            <Workspace>
              <EventSummariesPage />
            </Workspace>
          </ProtectedRoute>
        }
      />
      <Route
        path="/alerts"
        element={
          <ProtectedRoute>
            <Workspace>
              <AlertsPage />
            </Workspace>
          </ProtectedRoute>
        }
      />
      <Route
        path="/frames"
        element={
          <ProtectedRoute>
            <Workspace>
              <FrameExplorerPage />
            </Workspace>
          </ProtectedRoute>
        }
      />
      <Route
        path="/analyst"
        element={
          <ProtectedRoute>
            <Workspace>
              <AnalystPage />
            </Workspace>
          </ProtectedRoute>
        }
      />
      <Route
        path="/summaries"
        element={
          <ProtectedRoute>
            <Workspace>
              <SummariesPage />
            </Workspace>
          </ProtectedRoute>
        }
      />
      <Route
        path="/demo-scenarios"
        element={
          <ProtectedRoute>
            <Workspace>
              <DemoScenariosPage />
            </Workspace>
          </ProtectedRoute>
        }
      />
      <Route
        path="/analytics"
        element={
          <ProtectedRoute>
            <Workspace>
              <AnalyticsPage />
            </Workspace>
          </ProtectedRoute>
        }
      />
      <Route
        path="/system"
        element={
          <ProtectedRoute>
            <Workspace>
              <SystemPage />
            </Workspace>
          </ProtectedRoute>
        }
      />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  );
}
