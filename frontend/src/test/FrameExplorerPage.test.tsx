import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import type { Frame } from "../types/api";
import { api } from "../services/api";
import FrameExplorerPage from "../pages/FrameExplorerPage";

vi.mock("../services/api", () => ({
  api: { get: vi.fn() },
  errorMessage: (_error: unknown, fallback: string) => fallback,
}));

vi.mock("../components/FrameImage", () => ({
  FrameImage: ({ alt }: { alt: string }) => <img alt={alt} />,
}));

const frame: Frame = {
  id: "frame-gemini-001",
  video_id: "video-001",
  session_id: "session-001",
  frame_number: 1,
  timestamp: "2026-12-02T10:00:00Z",
  image_path: "frame.jpg",
  caption: "A person is standing near the gate.",
  location: "main_gate",
  altitude: null,
  drone_location: {},
  metadata: { vision_provider: "gemini", simulated: false, confidence_available: true },
  objects: [
    {
      id: "object-001",
      category: "person",
      description: "person standing",
      attributes: {},
      confidence: 0.72,
      correlation_id: null,
    },
  ],
};

describe("FrameExplorerPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    // Session dropdown loader (new UTC/session filters) must resolve to an array.
    vi.mocked(api.get).mockImplementation((url: string) => {
      if (url === "/monitoring/sessions") return Promise.resolve({ data: [] } as never);
      return Promise.resolve({ data: [] } as never);
    });
  });

  it("renders the search interface and empty state", () => {
    render(
      <MemoryRouter>
        <FrameExplorerPage />
      </MemoryRouter>
    );
    expect(screen.getByPlaceholderText(/blue truck, person near gate, vehicle/)).toBeInTheDocument();
    expect(screen.getByText(/Search the frame index/)).toBeInTheDocument();
  });

  it("labels model-reported confidence as uncalibrated in frame details", async () => {
    vi.mocked(api.get).mockResolvedValue({
      data: [{ frame, match_type: "fts", score: null }],
    } as never);

    render(
      <MemoryRouter>
        <FrameExplorerPage />
      </MemoryRouter>
    );

    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    fireEvent.click(await screen.findByAltText("Frame 1"));

    await waitFor(() => {
      expect(screen.getByText("model-reported (uncalibrated): 0.72")).toBeInTheDocument();
    });
  });
});
