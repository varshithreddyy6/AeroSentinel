import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import FrameExplorerPage from "../pages/FrameExplorerPage";

describe("FrameExplorerPage", () => {
  it("renders the search interface and empty state", () => {
    render(
      <MemoryRouter>
        <FrameExplorerPage />
      </MemoryRouter>
    );
    expect(screen.getByPlaceholderText(/blue truck, person near gate, vehicle/)).toBeInTheDocument();
    expect(screen.getByText(/Search the frame index/)).toBeInTheDocument();
  });
});
