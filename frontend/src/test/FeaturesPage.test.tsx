import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import FeaturesPage from "../pages/FeaturesPage";
import { AuthProvider } from "../contexts/AuthContext";
import { ProtectedRoute } from "../components/ProtectedRoute";

vi.mock("../services/api", () => ({
  AUTH_TOKEN_KEY: "dsa_token",
  api: {
    get: vi.fn().mockResolvedValue({ data: { id: "u1", email: "t@t.dev" } }),
    post: vi.fn(),
  },
  errorMessage: (e: unknown) => (e instanceof Error ? e.message : "error"),
}));

function renderAt(path: string, element: React.ReactElement) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <Routes>
          <Route path="/features" element={<ProtectedRoute>{element}</ProtectedRoute>} />
          <Route path="/signin" element={<p>SIGN IN PAGE</p>} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>
  );
}

describe("FeaturesPage", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("redirects unauthenticated users to sign in", async () => {
    renderAt("/features", <FeaturesPage />);
    expect(await screen.findByText("SIGN IN PAGE")).toBeInTheDocument();
  });

  it("renders all twelve feature cards when authenticated", async () => {
    localStorage.setItem("dsa_token", "test-token");
    render(
      <MemoryRouter initialEntries={["/features"]}>
        <AuthProvider>
          <FeaturesPage />
        </AuthProvider>
      </MemoryRouter>
    );
    await waitFor(() => {
      expect(screen.getByText("Live Drone Monitoring")).toBeInTheDocument();
    });
    const expected = [
      "Live Drone Monitoring",
      "Video Analysis",
      "Telemetry Monitoring",
      "Event Detection & Activity Logs",
      "Security Alerts",
      "Frame Explorer & Search",
      "AI Security Analyst",
      "Contextual Event Summaries",
      "Video Summarization",
      "Demo Scenarios",
      "System Analytics",
      "Testing & System Information",
    ];
    for (const title of expected) {
      expect(screen.getByText(title)).toBeInTheDocument();
    }
    expect(screen.queryByText("t@t.dev")).not.toBeInTheDocument();
  });
});
