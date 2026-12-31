import { Link } from "react-router-dom";
import { ArrowLeft } from "lucide-react";

export function PageHeader({
  title,
  description,
  backTo = "/features",
  backLabel = "Features",
  showBack = true,
  actions,
}: {
  title: string;
  description?: string;
  backTo?: string;
  backLabel?: string;
  showBack?: boolean;
  actions?: React.ReactNode;
}) {
  return (
    <div className="mb-6">
      {showBack && (
        <Link
          to={backTo}
          className="mb-4 inline-flex items-center gap-1.5 text-sm font-semibold text-brand-600 transition-colors hover:text-brand-800"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to {backLabel}
        </Link>
      )}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="font-display text-3xl font-semibold tracking-tight text-ink-900 sm:text-4xl">
            {title}
          </h1>
          {description && (
            <p className="mt-2 max-w-2xl text-base leading-relaxed text-ink-500">
              {description}
            </p>
          )}
        </div>
        {actions && <div className="flex items-center gap-2">{actions}</div>}
      </div>
    </div>
  );
}
