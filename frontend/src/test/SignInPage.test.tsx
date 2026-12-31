import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import userEvent from "@testing-library/user-event";
import SignInPage from "../pages/SignInPage";
import { AuthProvider } from "../contexts/AuthContext";
import { AUTH_TOKEN_KEY, api } from "../services/api";

vi.mock("../services/api", () => ({
  api: {
    get: vi.fn(),
    post: vi.fn(),
    delete: vi.fn(),
  },
  AUTH_TOKEN_KEY: "dsa_token",
  BACKEND_WARMING_EVENT: "aerosentinel:backend-warming",
  BACKEND_READY_EVENT: "aerosentinel:backend-ready",
  errorMessage: (error: unknown) => (error instanceof Error ? error.message : "Authentication failed"),
}));

function renderSignIn(
  initialEntry: string | { pathname: string; state?: unknown } = "/signin"
) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <AuthProvider>
        <Routes>
          <Route path="/signin" element={<SignInPage />} />
          <Route path="/features" element={<p>Features dashboard</p>} />
          <Route path="/" element={<p>Landing page</p>} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>
  );
}

function mockSuccessfulLogin() {
  vi.mocked(api.post).mockResolvedValueOnce({
    data: {
      access_token: "fresh-login-token",
      user: { id: "user-1", email: "operator.demo@example.test" },
    },
  } as never);
}

async function submitLogin(container: HTMLElement) {
  const user = userEvent.setup();
  await user.type(screen.getByPlaceholderText(/you@example.com/), "operator.demo@example.test");
  await user.type(screen.getByPlaceholderText(/Your password/), "disposable-passphrase-2026");
  await user.click(container.querySelector('button[type="submit"]') as HTMLElement);
}

beforeEach(() => {
  localStorage.clear();
  vi.clearAllMocks();
});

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

  it("starts with empty credentials and does not expose a prefilled demo account", () => {
    renderSignIn();
    expect(screen.getByLabelText("Email")).toHaveValue("");
    expect(screen.getByLabelText("Password")).toHaveValue("");
    expect(screen.queryByText(/demo account|shared credentials/i)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Register" })).toBeInTheDocument();
  });

  it("switches between sign in and register modes", async () => {
    const user = userEvent.setup();
    renderSignIn();

    await user.click(screen.getByRole("button", { name: "Register" }));
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Create account/ })).toBeInTheDocument();
    });
    expect(screen.getByPlaceholderText(/8\+ chars, at least one letter and one digit/)).toBeInTheDocument();
  });

  it("routes a successful login from the landing page to the features dashboard", async () => {
    mockSuccessfulLogin();
    const { container } = renderSignIn({ pathname: "/signin", state: { from: "/" } });

    await submitLogin(container);

    expect(await screen.findByText("Features dashboard")).toBeInTheDocument();
    expect(screen.queryByText("Landing page")).not.toBeInTheDocument();
    expect(localStorage.getItem(AUTH_TOKEN_KEY)).toBe("fresh-login-token");
  });

  it("does not let late validation of an old token erase a new login", async () => {
    localStorage.setItem(AUTH_TOKEN_KEY, "expired-token-from-previous-session");
    let rejectRestore!: (reason: Error) => void;
    vi.mocked(api.get).mockReturnValueOnce(
      new Promise((_, reject) => {
        rejectRestore = reject;
      }) as never
    );
    mockSuccessfulLogin();
    const { container } = renderSignIn();

    await waitFor(() => expect(api.get).toHaveBeenCalledWith("/auth/me"));
    await submitLogin(container);
    expect(await screen.findByText("Features dashboard")).toBeInTheDocument();

    rejectRestore(new Error("stale session was revoked"));
    await waitFor(() => {
      expect(localStorage.getItem(AUTH_TOKEN_KEY)).toBe("fresh-login-token");
    });
    expect(screen.getByText("Features dashboard")).toBeInTheDocument();
  });
});
