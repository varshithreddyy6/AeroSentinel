import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import DemoScenariosPage from "../pages/DemoScenariosPage";

const { apiPost } = vi.hoisted(() => ({ apiPost: vi.fn() }));

vi.mock("../services/api", () => ({
  api: { get: vi.fn(), post: (...args: unknown[]) => apiPost(...args) },
  errorMessage: (_error: unknown, fallback: string) => fallback,
}));

vi.mock("../hooks/useAsync", () => ({
  useAsync: () => ({
    data: [{ id: "session-demo-001", name: "Walkthrough session", status: "stopped" }],
    loading: false,
    error: null,
  }),
}));

describe("DemoScenariosPage session targeting", () => {
  beforeEach(() => apiPost.mockReset());

  it("loads a deterministic scenario into the selected monitoring session", async () => {
    apiPost.mockResolvedValue({
      data: {
        frames_created: 3,
        session_id: "session-demo-001",
        label: "SIMULATED observations",
      },
    });

    render(
      <MemoryRouter>
        <DemoScenariosPage />
      </MemoryRouter>
    );

    fireEvent.change(screen.getByLabelText(/Target monitoring session/), {
      target: { value: "session-demo-001" },
    });
    fireEvent.click(screen.getAllByRole("button", { name: /Load scenario/ })[0]);

    await waitFor(() => {
      expect(apiPost).toHaveBeenCalledWith("/videos/simulate", {
        scenario: "normal_activity",
        session_id: "session-demo-001",
      });
    });
    expect(await screen.findByText(/Loaded 3 simulated frame/)).toBeInTheDocument();
  });
});
