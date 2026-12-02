import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Eye, EyeOff, Lock, Mail, Radar, ArrowRight, CheckCircle2 } from "lucide-react";
import { useAuth } from "../contexts/AuthContext";
import { errorMessage } from "../services/api";
import { BrandName, Logo } from "../layouts/AppHeader";

export default function SignInPage() {
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/features";

  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [errors, setErrors] = useState<{ email?: string; password?: string }>({});
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const validate = () => {
    const next: { email?: string; password?: string } = {};
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) next.email = "Enter a valid email address.";
    if (mode === "register" && password.length < 8) next.password = "Password must be at least 8 characters.";
    if (mode === "login" && !password) next.password = "Password is required.";
    setErrors(next);
    return Object.keys(next).length === 0;
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitError(null);
    if (!validate()) return;
    setLoading(true);
    try {
      if (mode === "login") await login(email, password);
      else await register(email, password);
      navigate(from, { replace: true });
    } catch (err) {
      setSubmitError(errorMessage(err, "Authentication failed"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      {/* Left: identity panel */}
      <div className="relative hidden overflow-hidden bg-navy-950 p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div
          className="absolute inset-0 opacity-70"
          style={{
            backgroundImage:
              "radial-gradient(45% 40% at 80% 20%, rgba(43, 98, 224, 0.5) 0%, rgba(43, 98, 224, 0) 65%), radial-gradient(40% 40% at 15% 85%, rgba(22, 57, 107, 0.7) 0%, rgba(22, 57, 107, 0) 60%)",
          }}
        />
        <div className="relative flex items-center gap-2.5">
          <Logo />
          <BrandName light />
        </div>
        <div className="relative">
          <span className="badge border border-white/20 bg-white/10 text-brand-200">
            <Radar className="h-3.5 w-3.5" /> Operations console
          </span>
          <h1 className="mt-5 font-display text-3xl font-semibold leading-tight tracking-tight">
            Intelligent drone security, on your property.
          </h1>
          <p className="mt-4 max-w-md text-white/65">
            Sign in to monitor drone telemetry, process video, explore indexed frames, and work with
            the AI security analyst.
          </p>
          <ul className="mt-8 space-y-3 text-sm text-white/80">
            {[
              "Simulated drone monitoring with validated telemetry",
              "Real video & image processing with frame indexing",
              "Evidence-backed AI analyst conversations",
            ].map((item) => (
              <li key={item} className="flex items-center gap-2.5">
                <span className="flex h-5 w-5 items-center justify-center rounded-full bg-green-500/20 text-green-300">
                  <CheckCircle2 className="h-4 w-4" />
                </span>
                {item}
              </li>
            ))}
          </ul>
        </div>
        <p className="relative text-xs text-white/40">
          Local demonstration deployment · Simulated telemetry is clearly labelled
        </p>
      </div>

      {/* Right: form */}
      <div className="flex items-center justify-center bg-canvas px-4 py-12 sm:px-6">
        <div className="w-full max-w-sm">
          <div className="mb-8 flex items-center gap-2.5 lg:hidden">
            <Logo />
            <BrandName />
          </div>

          <h2 className="font-display text-2xl font-semibold tracking-tight text-ink-900">
            {mode === "login" ? "Welcome back" : "Create your account"}
          </h2>
          <p className="mt-1.5 text-sm text-ink-500">
            {mode === "login"
              ? "Sign in to access the drone security console."
              : "Register a local account to start the demonstration."}
          </p>

          {/* mode switch */}
          <div className="mt-6 grid grid-cols-2 rounded-xl border border-line bg-white p-1">
            {(["login", "register"] as const).map((m) => (
              <button
                key={m}
                onClick={() => {
                  setMode(m);
                  setSubmitError(null);
                  setErrors({});
                }}
                className={`rounded-lg py-2 text-sm font-semibold transition-colors ${
                  mode === m ? "bg-navy-900 text-white" : "text-ink-500 hover:text-ink-900"
                }`}
              >
                {m === "login" ? "Sign in" : "Register"}
              </button>
            ))}
          </div>

          <form onSubmit={submit} className="mt-6 space-y-4" noValidate>
            <div>
              <label className="mb-1.5 block text-sm font-medium text-ink-700" htmlFor="email">
                Email
              </label>
              <div className="relative">
                <Mail className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-300" />
                <input
                  id="email"
                  type="email"
                  className={`input pl-10 ${errors.email ? "border-danger focus:border-danger focus:ring-red-100" : ""}`}
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  autoComplete="email"
                />
              </div>
              {errors.email && <p className="mt-1 text-xs text-danger">{errors.email}</p>}
            </div>

            <div>
              <label className="mb-1.5 block text-sm font-medium text-ink-700" htmlFor="password">
                Password
              </label>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-300" />
                <input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  className={`input pl-10 pr-10 ${errors.password ? "border-danger focus:border-danger focus:ring-red-100" : ""}`}
                  placeholder={mode === "register" ? "At least 8 characters" : "Your password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete={mode === "login" ? "current-password" : "new-password"}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-ink-400 hover:text-ink-700"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              {errors.password && <p className="mt-1 text-xs text-danger">{errors.password}</p>}
            </div>

            {submitError && (
              <div className="rounded-lg border border-red-100 bg-red-50 px-3 py-2 text-sm text-red-700">
                {submitError}
              </div>
            )}

            <button type="submit" disabled={loading} className="btn-primary w-full">
              {loading ? (
                <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />
              ) : (
                <>
                  {mode === "login" ? "Sign in" : "Create account"}
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>
          </form>

          <div className="mt-6 rounded-xl border border-line bg-white p-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-ink-400">Demo account</p>
            <p className="mt-1.5 font-mono text-xs text-ink-700">
              Email: <span className="font-semibold">demo@flytbase.dev</span>
            </p>
            <p className="font-mono text-xs text-ink-700">
              Password: <span className="font-semibold">password123</span>
            </p>
            <p className="mt-1.5 text-[11px] text-ink-400">
              Or register a new local account above - no email verification required for this local
              demonstration.
            </p>
          </div>

          <p className="mt-6 text-center text-sm text-ink-500">
            Just exploring?{" "}
            <Link to="/" className="font-medium text-brand-600 hover:text-brand-800">
              Back to landing page
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
