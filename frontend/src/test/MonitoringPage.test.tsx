import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import MonitoringPage from "../pages/MonitoringPage";

const apiGet = vi.fn();

vi.mock("../services/api", () => ({
  api: {
    get: (...args: unknown[]) => apiGet(...args),
    post: vi.fn(),
  },
  errorMessage: (_error: unknown, fallback: string) => fallback,
}));

describe("MonitoringPage lifecycle controls", () => {
  afterEach(() => apiGet.mockReset());

  it("does not offer stop for a stopped session", async () => {
    apiGet.mockImplementation((url: string) =>
      Promise.resolve({
        data:
          url === "/health"
            ? { thresholds: { low_battery_pct: 20, max_altitude_m: 120 } }
            : {
                active: false,
                session: {
                  id: "stopped-session",
                  drone_id: "demo-drone",
                  status: "stopped",
                  start_time: null,
                },
                latest_telemetry: null,
                simulation_label: "SIMULATED TELEMETRY",
              },
      })
    );

    render(
      <MemoryRouter>
        <MonitoringPage />
      </MemoryRouter>
    );

    expect(await screen.findByText("No telemetry yet — start a session")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Start/ })).toBeEnabled();
    expect(screen.getByRole("button", { name: /Stop/ })).toBeDisabled();
  });
});
