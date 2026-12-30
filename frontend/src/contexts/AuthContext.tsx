import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { AUTH_TOKEN_KEY, api } from "../services/api";
import type { User } from "../types/api";

interface AuthState {
  user: User | null;
  token: string | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  deleteAccount: () => Promise<void>;
}

const AuthContext = createContext<AuthState | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const stored = localStorage.getItem(AUTH_TOKEN_KEY);
    if (!stored) {
      setLoading(false);
      return;
    }
    api
      .get<User>("/auth/me")
      .then((res) => {
        // Do not let a late bootstrap response replace a token established by
        // a newer login while session restoration was in flight.
        if (localStorage.getItem(AUTH_TOKEN_KEY) !== stored) return;
        setToken(stored);
        setUser(res.data);
      })
      .catch(() => {
        // A failed validation only invalidates the same token it checked.
        // Login/logout may have replaced it while this request was pending.
        if (localStorage.getItem(AUTH_TOKEN_KEY) === stored) {
          localStorage.removeItem(AUTH_TOKEN_KEY);
        }
      })
      .finally(() => setLoading(false));
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const res = await api.post<{ access_token: string; user: User }>("/auth/login", {
      email,
      password,
    });
    localStorage.setItem(AUTH_TOKEN_KEY, res.data.access_token);
    setToken(res.data.access_token);
    setUser(res.data.user);
  }, []);

  const register = useCallback(async (email: string, password: string) => {
    const res = await api.post<{ access_token: string; user: User }>("/auth/register", {
      email,
      password,
    });
    localStorage.setItem(AUTH_TOKEN_KEY, res.data.access_token);
    setToken(res.data.access_token);
    setUser(res.data.user);
  }, []);

  const logout = useCallback(async () => {
    try {
      // Revoke all server-side tokens before dropping the client credential.
      // The local session is still cleared if the API is unreachable.
      if (localStorage.getItem(AUTH_TOKEN_KEY)) {
        await api.post("/auth/logout");
      }
    } catch {
      // Local logout must remain available during an API outage.
    } finally {
      localStorage.removeItem(AUTH_TOKEN_KEY);
      setToken(null);
      setUser(null);
    }
  }, []);

  const deleteAccount = useCallback(async () => {
    // F-15: delete the account and all owned data on the server, then clear
    // the local session and return to sign-in.
    await api.delete("/auth/account");
    localStorage.removeItem(AUTH_TOKEN_KEY);
    setToken(null);
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({ user, token, loading, login, register, logout, deleteAccount }),
    [user, token, loading, login, register, logout, deleteAccount]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
