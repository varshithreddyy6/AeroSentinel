import { useCallback, useEffect, useRef, useState } from "react";

/** Minimal data-fetching hook with loading / error / refetch state.
 *
 * UX-01 fix: a monotonically increasing request ID guards against stale
 * responses. When deps change quickly, an older request that finishes last
 * is ignored instead of overwriting the newer result.
 */
export function useAsync<T>(
  fn: () => Promise<T>,
  deps: unknown[] = [],
  options: { immediate?: boolean; enabled?: boolean } = {}
) {
  const { immediate = true, enabled = true } = options;
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(immediate);
  const [error, setError] = useState<string | null>(null);
  const fnRef = useRef(fn);
  fnRef.current = fn;
  const requestId = useRef(0);

  const run = useCallback(async () => {
    const id = requestId.current + 1;
    requestId.current = id;
    setLoading(true);
    setError(null);
    try {
      const result = await fnRef.current();
      // Ignore stale responses from an older request.
      if (requestId.current === id) {
        setData(result);
      }
    } catch (e) {
      if (requestId.current === id) {
        setError(e instanceof Error ? e.message : "Request failed");
      }
    } finally {
      if (requestId.current === id) {
        setLoading(false);
      }
    }
  }, []);

  const isFirstRef = useRef(true);

  useEffect(() => {
    if (enabled && (immediate || !isFirstRef.current)) run();
    isFirstRef.current = false;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  const clearError = useCallback(() => setError(null), []);

  return { data, loading, error, refetch: run, clearError, setData };
}
