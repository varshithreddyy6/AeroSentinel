import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import LiveOperationsPage from "../pages/LiveOperationsPage";

const { apiGet, apiPost } = vi.hoisted(() => ({ apiGet: vi.fn(), apiPost: vi.fn() }));

vi.mock("../services/api", () => ({
  api: {
    get: (...args: unknown[]) => apiGet(...args),
    post: (...args: unknown[]) => apiPost(...args),
  },
  errorMessage: (_error: unknown, fallback: string) => fallback,
}));

type Deferred<T> = {
  promise: Promise<T>;
  resolve: (value: T) => void;
};

function deferred<T>(): Deferred<T> {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => { resolve = done; });
  return { promise, resolve };
}

function patrolStatus(state: string, running: boolean) {
  return {
    session_id: "session-1",
    state,
    frame_index: state === "docked" ? 0 : 1,
    mission_time_seconds: state === "docked" ? 0 : 1,
    video_path: "demo.mp4",
    sample_interval: 2,
    speed: 1,
    duration_seconds: 60,
    running,
    simulation_label: "SIMULATED PATROL",
    simulated: true,
  };
}

describe("LiveOperationsPage status polling", () => {
  afterEach(() => {
    apiGet.mockReset();
    apiPost.mockReset();
  });

  it("applies a newer poll even while an older poll is still in flight", async () => {
    const statusRequests: Array<Deferred<{ data: ReturnType<typeof patrolStatus> }>> = [];
    apiGet.mockImplementation((url: string) => {
      if (url === "/monitoring/sessions") {
        return Promise.resolve({
          data: [{ id: "session-1", name: "Demo session", status: "stopped" }],
        });
      }
      if (url === "/patrol-stream/session-1/status") {
        const request = deferred<{ data: ReturnType<typeof patrolStatus> }>();
        statusRequests.push(request);
        return request.promise;
      }
      if (url.startsWith("/patrol/")) return Promise.resolve({ data: { results: [] } });
      return Promise.resolve({ data: { results: [] } });
    });
    apiPost.mockResolvedValue({ data: patrolStatus("launching", true) });

    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <LiveOperationsPage />
      </MemoryRouter>,
    );

    await waitFor(() => expect(statusRequests).toHaveLength(1));
    await user.click(screen.getByRole("button", { name: /Run Patrol/ }));
    await waitFor(() => expect(statusRequests).toHaveLength(2));

    // Start another refresh while the post-action poll is unresolved. The
    // earlier response must remain usable until a newer response is applied.
    await user.click(screen.getByRole("button", { name: /Refresh/ }));
    await waitFor(() => expect(statusRequests).toHaveLength(3));

    await act(async () => {
      statusRequests[1].resolve({ data: patrolStatus("patrol", true) });
    });
    expect(await screen.findByText("Mission: Patrol")).toBeInTheDocument();

    // A late result from the original pre-action poll must not roll the page
    // back to Docked; the latest request can then advance it to Returning.
    await act(async () => {
      statusRequests[0].resolve({ data: patrolStatus("docked", false) });
      statusRequests[2].resolve({ data: patrolStatus("returning", true) });
    });
    expect(await screen.findByText("Mission: Returning")).toBeInTheDocument();
    expect(screen.queryByText("Mission: Docked")).not.toBeInTheDocument();
  });

  it("disables Pause and Stop after a running patrol naturally returns to Docked", async () => {
    let latestStatus = patrolStatus("docked", false);
    apiGet.mockImplementation((url: string) => {
      if (url === "/monitoring/sessions") {
        return Promise.resolve({
          data: [{ id: "session-1", name: "Demo session", status: "stopped" }],
        });
      }
      if (url === "/patrol-stream/session-1/status") {
        return Promise.resolve({ data: latestStatus });
      }
      return Promise.resolve({ data: { results: [] } });
    });
    apiPost.mockImplementation(async (url: string) => {
      if (url === "/patrol-stream/start") {
        latestStatus = patrolStatus("patrol", true);
        return { data: patrolStatus("launching", true) };
      }
      return { data: latestStatus };
    });

    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <LiveOperationsPage />
      </MemoryRouter>,
    );

    await user.click(await screen.findByRole("button", { name: /Run Patrol/ }));
    expect(await screen.findByText("Mission: Patrol")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Pause/ })).toBeEnabled();
    expect(screen.getByRole("button", { name: /Stop/ })).toBeEnabled();

    latestStatus = patrolStatus("docked", false);
    await user.click(screen.getByRole("button", { name: /Refresh/ }));
    expect(await screen.findByText("Mission: Docked")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Pause/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Stop/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Run Patrol/ })).toBeEnabled();
  });

  it("keeps Stop available for an active mission when worker liveness is stale", async () => {
    apiGet.mockImplementation((url: string) => {
      if (url === "/monitoring/sessions") {
        return Promise.resolve({
          data: [{ id: "session-1", name: "Demo session", status: "stopped" }],
        });
      }
      if (url === "/patrol-stream/session-1/status") {
        return Promise.resolve({ data: patrolStatus("patrol", false) });
      }
      return Promise.resolve({ data: { results: [] } });
    });

    render(
      <MemoryRouter>
        <LiveOperationsPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText("Mission: Patrol")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Stop/ })).toBeEnabled();
    expect(screen.getByRole("button", { name: /Run Patrol/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Pause/ })).toBeDisabled();
  });
});
