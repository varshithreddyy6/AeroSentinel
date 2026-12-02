import { describe, expect, it } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import userEvent from "@testing-library/user-event";
import SignInPage from "../pages/SignInPage";
import { AuthProvider } from "../contexts/AuthContext";

function renderSignIn() {
  return render(
    <MemoryRouter>
      <AuthProvider>
        <SignInPage />
      </AuthProvider>
    </MemoryRouter>
  );
}

describe("SignInPage", () => {
  it("validates email and password fields", async () => {
    const user = userEvent.setup();
    const { container } = renderSignIn();

    await user.type(screen.getByPlaceholderText(/you@example.com/), "not-an-email");
    const submit = container.querySelector('button[type="submit"]') as HTMLElement;
    await user.click(submit);

    expect(await screen.findByText(/valid email address/)).toBeInTheDocument();
  });

  it("shows the password visibility toggle", async () => {
    const user = userEvent.setup();
    renderSignIn();

    const toggle = screen.getByLabelText(/Show password/);
    expect(toggle).toBeInTheDocument();
    await user.click(toggle);
    expect(screen.getByLabelText(/Hide password/)).toBeInTheDocument();
  });

  it("shows the demo account credentials", () => {
    renderSignIn();
    expect(screen.getByText(/demo@flytbase\.dev/)).toBeInTheDocument();
    expect(screen.getByText(/password123/)).toBeInTheDocument();
  });

  it("switches between sign in and register modes", async () => {
    const user = userEvent.setup();
    renderSignIn();

    await user.click(screen.getByRole("button", { name: "Register" }));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Create account/ })).toBeInTheDocument();
    });
    expect(screen.getByPlaceholderText(/At least 8 characters/)).toBeInTheDocument();
  });
});
