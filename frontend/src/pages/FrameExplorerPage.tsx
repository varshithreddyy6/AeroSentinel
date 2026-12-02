import { useState } from "react";
import { Search, Images, MapPin, Clock, Layers } from "lucide-react";
import { api, errorMessage, frameImageUrl } from "../services/api";
import { PageHeader } from "../components/PageHeader";
import { Badge, EmptyState, ErrorBanner, LoadingState, Modal } from "../components/ui";
import type { Frame } from "../types/api";

interface SearchResult {
  frame: Frame;
  match_type: string;
  score: number | null;
}

export default function FrameExplorerPage() {
  const [query, setQuery] = useState("");
  const [objectType, setObjectType] = useState("");
  const [objectDesc, setObjectDesc] = useState("");
  const [location, setLocation] = useState("");
  const [results, setResults] = useState<SearchResult[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Frame | null>(null);

  const runSearch = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.get<SearchResult[]>("/frames/search", {
        params: {
          query: query || undefined,
          object_type: objectType || undefined,
          object_description: objectDesc || undefined,
          location: location || undefined,
          limit: 40,
        },
      });
      setResults(res.data);
    } catch (e) {
      setError(errorMessage(e, "Search failed"));
      setResults(null);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Frame Explorer & Search"
        description="Every processed frame is indexed with caption, objects, location and timestamp. Search with full text (SQLite FTS5) or structured filters."
      />

      <div className="card mb-6 p-5">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-end">
          <div className="flex-1">
            <label className="text-xs font-semibold uppercase tracking-wide text-ink-400">
              Full-text search
            </label>
            <div className="relative mt-1.5">
              <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-300" />
              <input
                className="input pl-10"
                placeholder="e.g. blue truck, person near gate, vehicle"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && runSearch()}
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:flex">
            <div>
              <label className="text-xs font-semibold uppercase tracking-wide text-ink-400">
                Object type
              </label>
              <select
                className="input mt-1.5"
                value={objectType}
                onChange={(e) => setObjectType(e.target.value)}
              >
                <option value="">Any</option>
                <option value="vehicle">vehicle</option>
                <option value="person">person</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-semibold uppercase tracking-wide text-ink-400">
                Object description
              </label>
              <input
                className="input mt-1.5"
                placeholder="blue pickup truck"
                value={objectDesc}
                onChange={(e) => setObjectDesc(e.target.value)}
              />
            </div>
            <div>
              <label className="text-xs font-semibold uppercase tracking-wide text-ink-400">
                Location
              </label>
              <select
                className="input mt-1.5"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
              >
                <option value="">Any</option>
                {["main_gate", "parking_area", "garage", "perimeter", "backyard", "unknown_zone"].map(
                  (z) => (
                    <option key={z} value={z}>
                      {z}
                    </option>
                  )
                )}
              </select>
            </div>
          </div>
          <button className="btn-primary" onClick={runSearch} disabled={loading}>
            <Search className="h-4 w-4" /> Search
          </button>
        </div>
      </div>

      {error && <div className="mb-4"><ErrorBanner message={error} onDismiss={() => setError(null)} /></div>}

      {loading ? (
        <LoadingState label="Searching indexed frames…" />
      ) : results === null ? (
        <EmptyState
          icon={<Images className="h-8 w-8" />}
          title="Search the frame index"
          description="Enter a description or use filters to retrieve previously stored frame observations."
          action={
            <button className="btn-primary" onClick={runSearch}>
              <Search className="h-4 w-4" /> Run search
            </button>
          }
        />
      ) : results.length === 0 ? (
        <EmptyState
          icon={<Images className="h-8 w-8" />}
          title="No frames match your search"
          description="Try a broader query or adjust the filters. The database has no matching evidence for this query."
        />
      ) : (
        <>
          <div className="mb-4 flex items-center gap-2 text-sm text-ink-500">
            <Layers className="h-4 w-4 text-brand-600" />
            {results.length} frame(s) found
            <Badge tone="neutral">match: {results[0].match_type}</Badge>
          </div>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
            {results.map((r) => (
              <button
                key={r.frame.id}
                onClick={() => setSelected(r.frame)}
                className="group overflow-hidden rounded-xl border border-line bg-white text-left transition-all hover:-translate-y-0.5 hover:shadow-card-hover"
              >
                <img
                  src={frameImageUrl(r.frame.id)}
                  alt={`Frame ${r.frame.frame_number}`}
                  className="aspect-video w-full object-cover"
                />
                <div className="p-3">
                  <p className="line-clamp-2 text-xs leading-relaxed text-ink-700">{r.frame.caption}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-1.5">
                    <Badge tone="neutral">#{r.frame.frame_number}</Badge>
                    <Badge tone="info">{new Date(r.frame.timestamp).toLocaleTimeString()}</Badge>
                    {r.frame.location && <Badge tone="brand">{r.frame.location}</Badge>}
                  </div>
                  {r.frame.objects.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1">
                      {r.frame.objects.map((o) => (
                        <span key={o.id} className="rounded-md bg-ink-300/15 px-2 py-0.5 text-[11px] text-ink-700">
                          {o.description}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </button>
            ))}
          </div>
        </>
      )}

      <Modal open={selected !== null} title="Frame detail" onClose={() => setSelected(null)}>
        {selected && (
          <div className="space-y-4 text-sm">
            <img
              src={frameImageUrl(selected.id)}
              alt={`Frame ${selected.frame_number}`}
              className="w-full rounded-xl border border-line"
            />
            <div className="grid grid-cols-2 gap-3">
              <div>
                <p className="text-ink-400">Frame ID</p>
                <p className="font-mono text-xs text-ink-900">{selected.id.slice(0, 16)}…</p>
              </div>
              <div>
                <p className="text-ink-400">Frame number</p>
                <p className="font-medium text-ink-900">{selected.frame_number}</p>
              </div>
              <div>
                <p className="text-ink-400">Timestamp</p>
                <p className="font-medium text-ink-900">{new Date(selected.timestamp).toLocaleString()}</p>
              </div>
              <div>
                <p className="text-ink-400">Location</p>
                <p className="flex items-center gap-1 font-medium text-ink-900">
                  <MapPin className="h-3.5 w-3.5" /> {selected.location || "—"}
                </p>
              </div>
            </div>
            <div>
              <p className="text-ink-400">Caption</p>
              <p className="mt-1 leading-relaxed text-ink-700">{selected.caption}</p>
            </div>
            <div>
              <p className="flex items-center gap-1.5 text-ink-400">
                <Clock className="h-3.5 w-3.5" /> Detected objects ({selected.objects.length})
              </p>
              <div className="mt-1.5 space-y-1.5">
                {selected.objects.map((o) => (
                  <div key={o.id} className="flex flex-wrap items-center gap-2 rounded-lg bg-canvas px-3 py-2">
                    <Badge tone="brand">{o.category}</Badge>
                    <span className="text-ink-700">{o.description}</span>
                    {o.confidence != null && (
                      <span className="text-xs text-ink-400">confidence: {o.confidence}</span>
                    )}
                  </div>
                ))}
                {selected.objects.length === 0 && <span className="text-xs text-ink-400">No objects detected in this frame.</span>}
              </div>
            </div>
            {selected.metadata?.simulated && (
              <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-700">
                This observation is SIMULATED scenario output, not genuine VLM analysis.
              </p>
            )}
            <p className="text-[11px] text-ink-400">
              Vision provider: <span className="font-mono">{selected.metadata?.vision_provider ?? "unknown"}</span>
            </p>
          </div>
        )}
      </Modal>
    </div>
  );
}
