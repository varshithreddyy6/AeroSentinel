import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { FEATURES } from "../features";
import { PageHeader } from "../components/PageHeader";
import { useAuth } from "../contexts/AuthContext";

export default function FeaturesPage() {
  const { user } = useAuth();
  const categories = Array.from(new Set(FEATURES.map((f) => f.category)));

  return (
    <div>
      <PageHeader
        title="Features"
        description={`Select a capability to open its workspace. Everything here is backed by the local backend - ${user?.email ?? "your account"}.`}
      />

      <div className="space-y-12">
        {categories.map((category) => (
          <section key={category}>
            <h2 className="mb-5 font-display text-sm font-semibold uppercase tracking-[0.16em] text-brand-600">
              {category}
            </h2>
            <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {FEATURES.filter((f) => f.category === category).map((feature) => (
                <Link
                  key={feature.id}
                  to={feature.path}
                  className="card group flex flex-col p-6 transition-all duration-200 hover:-translate-y-1 hover:border-brand-200 hover:shadow-card-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-400"
                >
                  <div className="flex items-start justify-between">
                    <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-50 text-brand-600 transition-colors group-hover:bg-brand-600 group-hover:text-white">
                      <feature.icon className="h-6 w-6" />
                    </span>
                    <ArrowRight className="h-4 w-4 text-ink-300 transition-all group-hover:translate-x-0.5 group-hover:text-brand-600" />
                  </div>
                  <h3 className="mt-5 font-display text-base font-semibold text-ink-900">
                    {feature.title}
                  </h3>
                  <p className="mt-2 flex-1 text-sm leading-relaxed text-ink-500">
                    {feature.description}
                  </p>
                  <div className="mt-5 flex items-center gap-2">
                    <span className="text-xs font-semibold text-brand-600">Open workspace</span>
                    {feature.status && (
                      <span className="text-[11px] text-ink-400">· {feature.status}</span>
                    )}
                  </div>
                </Link>
              ))}
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
