import axios from "axios";

/**
 * Axios client. The token is attached from localStorage; on a 401 the app
 * is redirected to sign-in by the AuthContext listener.
 */
export const api = axios.create({
  baseURL: "/api",
  headers: { "Content-Type": "application/json" },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("dsa_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem("dsa_token");
      if (!window.location.pathname.startsWith("/signin")) {
        window.location.assign("/signin");
      }
    }
    return Promise.reject(error);
  }
);

/** Build a URL for a frame image. Browsers cannot attach Authorization
 * headers to <img src>, so the auth token is passed as a query parameter. */
export function frameImageUrl(frameId: string): string {
  const token = localStorage.getItem("dsa_token");
  const base = `/api/frames/${frameId}/image`;
  return token ? `${base}?token=${encodeURIComponent(token)}` : base;
}

/** Extract a readable error message from an axios error. */
export function errorMessage(error: unknown, fallback = "Something went wrong"): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail.map((d: { msg?: string }) => d.msg ?? "Invalid input").join("; ");
    }
    return error.message || fallback;
  }
  return fallback;
}
