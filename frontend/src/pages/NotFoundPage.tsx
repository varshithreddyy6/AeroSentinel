import { Link } from "react-router-dom";
import { Compass } from "lucide-react";

/** m6: a clear "Page not found" screen instead of silently redirecting to /. */
export default function NotFoundPage() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas px-4">
      <div className="card w-full max-w-md p-8 text-center">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-navy-900">
          <Compass className="h-7 w-7 text-brand-300" />
        </div>
        <p className="mt-5 font-display text-3xl font-semibold text-ink-900">404</p>
        <h1 className="mt-1 font-display text-xl font-semibold text-ink-900">
          Page not found
        </h1>
        <p className="mt-2 text-sm text-ink-500">
          The page you&apos;re looking for doesn&apos;t exist or may have been moved.
        </p>
        <Link to="/" className="btn-primary mt-6 inline-flex">
          Back to home
        </Link>
      </div>
    </div>
  );
}
