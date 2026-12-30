import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AuthProvider, useAuth } from "../contexts/AuthContext";
import { AUTH_TOKEN_KEY, api } from "../services/api";

vi.mock("../services/api", () => ({
  api: {
    get: vi.fn(),
    post: vi.fn(),
    delete: vi.fn(),
  },
  AUTH_TOKEN_KEY: "dsa_token",
}));

function LogoutButton() {
  const { logout } = useAuth();
  return <button onClick={logout}>Log out</button>;
}

function renderLogout() {
  return render(
    <AuthProvider>
      <LogoutButton />
    </AuthProvider>
  );
}

beforeEach(() => {
  localStorage.clear();
  vi.clearAllMocks();
});

describe("AuthContext logout", () => {
  it("revokes the server session before clearing the local token", async () => {
    vi.mocked(api.post).mockImplementationOnce(async () => {
      expect(localStorage.getItem(AUTH_TOKEN_KEY)).toBe("active-session-token");
      return { data: { message: "Logged out successfully" } } as never;
    });
    const user = userEvent.setup();
    renderLogout();
    localStorage.setItem(AUTH_TOKEN_KEY, "active-session-token");

    await user.click(screen.getByRole("button", { name: "Log out" }));

    await waitFor(() => expect(localStorage.getItem(AUTH_TOKEN_KEY)).toBeNull());
    expect(api.post).toHaveBeenCalledWith("/auth/logout");
  });

  it("still clears the local session if server-side revocation is unavailable", async () => {
    vi.mocked(api.post).mockRejectedValueOnce(new Error("API unavailable"));
    const user = userEvent.setup();
    renderLogout();
    localStorage.setItem(AUTH_TOKEN_KEY, "active-session-token");

    await user.click(screen.getByRole("button", { name: "Log out" }));

    await waitFor(() => expect(localStorage.getItem(AUTH_TOKEN_KEY)).toBeNull());
    expect(api.post).toHaveBeenCalledWith("/auth/logout");
  });
});
