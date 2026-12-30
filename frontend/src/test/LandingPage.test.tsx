import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import LandingPage from "../pages/LandingPage";

describe("LandingPage", () => {
  it("renders the hero headline and CTAs", () => {
    render(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>
    );
    expect(screen.getByText(/Intelligent Security/)).toBeInTheDocument();
    expect(screen.getByText(/Continuous Awareness/)).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /Get Started/ }).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("link", { name: /Explore Features/ }).length).toBeGreaterThan(0);
  });

  it("renders required sections", () => {
    render(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>
    );
    // Nav links and section eyebrows share these labels.
    expect(screen.getAllByText(/Capabilities/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/How it works/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Trust/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/AeroSentinel/).length).toBeGreaterThan(0);
    expect(screen.getByRole("heading", { name: /Local, evidence-focused review/ })).toBeInTheDocument();
  });
});
