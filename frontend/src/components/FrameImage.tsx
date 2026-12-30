import { useEffect, useState } from "react";
import { fetchFrameImageToken, frameImageUrl } from "../services/api";

/**
 * H5: renders a frame image by first fetching a short-lived, frame-bound
 * image token (5-minute expiry) from the API, then using that token in the
 * <img src>. This keeps the long-lived auth token out of URLs (browser
 * history, server logs, referer headers).
 */
export function FrameImage({
  frameId,
  alt,
  className,
}: {
  frameId: string;
  alt?: string;
  className?: string;
}) {
  // Keep the token paired with its frame. Mission Control reuses this
  // component while stepping through frames; without the id guard, React can
  // briefly render the new frame URL with the previous frame's token, receive
  // a 401, and leave the new image stuck in its fallback state.
  const [tokenState, setTokenState] = useState<{ frameId: string; token: string } | null>(null);
  const [failedFrameId, setFailedFrameId] = useState<string | null>(null);
  const token = tokenState?.frameId === frameId ? tokenState.token : null;
  const failed = failedFrameId === frameId;

  useEffect(() => {
    let cancelled = false;
    setTokenState((current) => current?.frameId === frameId ? current : null);
    setFailedFrameId((current) => current === frameId ? current : null);
    fetchFrameImageToken(frameId)
      .then((nextToken) => {
        if (!cancelled) {
          setTokenState({ frameId, token: nextToken });
          setFailedFrameId((current) => current === frameId ? null : current);
        }
      })
      .catch(() => {
        if (!cancelled) setFailedFrameId(frameId);
      });
    return () => {
      cancelled = true;
    };
  }, [frameId]);

  if (failed) {
    return (
      <div
        className={`flex items-center justify-center bg-canvas-2 text-xs text-ink-400 ${className ?? ""}`}
      >
        Image unavailable
      </div>
    );
  }

  return (
    <img
      src={token ? frameImageUrl(frameId, token) : undefined}
      alt={alt ?? `Frame ${frameId}`}
      className={className}
      loading="lazy"
      onError={() => {
        // Ignore an error event from a stale request if the component has
        // already moved on to another frame.
        if (tokenState?.frameId === frameId) setFailedFrameId(frameId);
      }}
    />
  );
}
