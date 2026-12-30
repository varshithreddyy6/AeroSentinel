import axios, { AxiosHeaders, type AxiosError } from "axios";

export const AUTH_TOKEN_KEY = "dsa_token";

/**
 * Axios client. Authentication endpoints are public; all other requests carry
 * the current bearer token. A 401 only invalidates the exact token used by that
 * request, so a late response from an expired session cannot erase a newer
 * token issued during sign-in.
 */
export const api = axios.create({
  baseURL: "/api",
  headers: { "Content-Type": "application/json" },
});

const isPublicAuthEndpoint = (url = "") => {
  const rawPath = url.split("?")[0];
  const path = rawPath.startsWith("/") ? rawPath.slice(1) : rawPath;
  return path === "auth/login" || path === "auth/register";
};

function tokenSentWith(error: AxiosError): string | null {
  const authorization = AxiosHeaders.from(error.config?.headers).get("Authorization");
  if (typeof authorization !== "string" || !authorization.toLowerCase().startsWith("bearer ")) {
    return null;
  }
  return authorization.slice(7);
}

api.interceptors.request.use((config) => {
  if (isPublicAuthEndpoint(config.url)) {
    delete config.headers.Authorization;
    return config;
  }
  const token = localStorage.getItem(AUTH_TOKEN_KEY);
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    if (error.response?.status === 401) {
      const failedToken = tokenSentWith(error);
      const currentToken = localStorage.getItem(AUTH_TOKEN_KEY);
      // Ignore unauthenticated 401s and stale responses after the current
      // session changed (login, logout, another tab, or token replacement).
      if (failedToken && currentToken === failedToken) {
        localStorage.removeItem(AUTH_TOKEN_KEY);
        if (!window.location.pathname.startsWith("/signin")) {
          window.location.assign("/signin");
        }
      }
    }
    return Promise.reject(error);
  }
);

/** Build a URL for a frame image.
 *
 * H5: browsers cannot attach Authorization headers to <img src>, so instead
 * of leaking the long-lived auth token in the URL we obtain a short-lived,
 * frame-bound image token (5-minute expiry) from the API and use it. Callers
 * that need a synchronous URL can use the cached token if present; prefer the
 * <FrameImage> component which fetches the token asynchronously. */
const _imageTokenCache = new Map<string, { token: string; expires: number }>();

export async function fetchFrameImageToken(frameId: string): Promise<string> {
  const cached = _imageTokenCache.get(frameId);
  if (cached && cached.expires > Date.now()) {
    return cached.token;
  }
  const res = await api.get<{ token: string }>(`/frames/${frameId}/image-token`);
  const token = res.data.token;
  _imageTokenCache.set(frameId, { token, expires: Date.now() + 4 * 60 * 1000 });
  return token;
}

export function frameImageUrl(frameId: string, token?: string): string {
  const base = `/api/frames/${frameId}/image`;
  return token ? `${base}?token=${encodeURIComponent(token)}` : base;
}

/** Extract a readable error message from an axios error.
 *
 * C5: map HTTP status codes to friendly messages before falling back to the
 * server-provided detail, so platform-level 429s and 5xx responses don't
 * surface as raw "Request failed with status code 429" text. */
export function errorMessage(error: unknown, fallback = "Something went wrong"): string {
  if (axios.isAxiosError(error)) {
    const status = error.response?.status;
    if (status === 429) {
      return "Too many requests - please wait a minute and try again.";
    }
    if (status && status >= 500) {
      return "Server temporarily unavailable - please try again shortly.";
    }
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail.map((d: { msg?: string }) => d.msg ?? "Invalid input").join("; ");
    }
    return error.message || fallback;
  }
  return fallback;
}
