import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { Upload, Play, ImagePlus, Layers, FileVideo, CheckCircle2 } from "lucide-react";
import { api, errorMessage } from "../services/api";
import { PageHeader } from "../components/PageHeader";
import { FrameImage } from "../components/FrameImage";
import { Badge, EmptyState, ErrorBanner, LoadingState, StatusDot } from "../components/ui";
import type { Frame, MonitoringSession, Video } from "../types/api";
import { formatLocalTime } from "../utils/dates";

interface FrameScope {
  scope: "video" | "session";
  id: string;
}

export default function VideoAnalysisPage() {
  const [sessions, setSessions] = useState<MonitoringSession[]>([]);
  const [sessionId, setSessionId] = useState("");
  const [videos, setVideos] = useState<Video[]>([]);
  const [selectedVideo, setSelectedVideo] = useState<Video | null>(null);
  const [frames, setFrames] = useState<Frame[]>([]);
  const [frameScope, setFrameScope] = useState<FrameScope | null>(null);
  const [hasMoreFrames, setHasMoreFrames] = useState(false);
  const [intervalError, setIntervalError] = useState<string | null>(null);
  const [loadingMoreFrames, setLoadingMoreFrames] = useState(false);
  const [interval, setIntervalSec] = useState("2");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const validateInterval = (): number | null => {
    const n = Number(interval);
    if (!Number.isFinite(n) || n < 0.5 || n > 60) {
      setIntervalError("Sampling interval must be between 0.5 and 60 seconds.");
      return null;
    }
    setIntervalError(null);
    return n;
  };
  const imageRef = useRef<HTMLInputElement>(null);

  const loadSessions = useCallback(async () => {
    try {
      const res = await api.get<MonitoringSession[]>("/monitoring/sessions");
      setSessions(res.data);
      if (!sessionId && res.data.length > 0) setSessionId(res.data[0].id);
    } catch (e) {
      setError(errorMessage(e, "Failed to load sessions"));
    }
  }, [sessionId]);

  const loadVideos = useCallback(async () => {
    try {
      const res = await api.get<Video[]>("/videos", { params: { session_id: sessionId || undefined } });
      setVideos(res.data);
    } catch (e) {
      setError(errorMessage(e, "Failed to load videos"));
    }
  }, [sessionId]);

  useEffect(() => {
    loadSessions();
  }, [loadSessions]);

  useEffect(() => {
    loadVideos();
  }, [loadVideos]);

  // NEW-08 fix: when the session changes, clear the selected video and frames
  // so stale data from the previous session does not remain on screen.
  useEffect(() => {
    setSelectedVideo(null);
    setFrames([]);
    setFrameScope(null);
    setHasMoreFrames(false);
  }, [sessionId]);

  const uploadVideo = async (file: File) => {
    if (!sessionId) {
      setError("Create or select a monitoring session first.");
      return;
    }
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("session_id", sessionId);
      const res = await api.post("/videos/upload", form, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setNotice(`Uploaded "${res.data.filename}". Starting frame extraction…`);
      // Set the uploaded video as selected so loadFrames uses video_id
      // (not session_id) when fetching frames after processing.
      setSelectedVideo(res.data);
      await processVideo(res.data.id);
    } catch (e) {
      setError(errorMessage(e, "Video upload failed"));
    } finally {
      setBusy(false);
    }
  };

  const processVideo = async (videoId: string) => {
    const sampleInterval = validateInterval();
    if (sampleInterval === null) return;
    setError(null);
    setBusy(true);
    try {
      // H6: processing is now backgrounded (202 Accepted). Poll status.
      const res = await api.post(`/videos/${videoId}/process`, {
        sample_interval_seconds: sampleInterval,
      });
      if (res.status === 202) {
        const pollStatus = async () => {
          for (let i = 0; i < 120; i++) {
            await new Promise((r) => setTimeout(r, 1000));
            const s = await api.get<{ processing_status: string; frames_processed: number; error_message?: string | null }>(
              `/videos/${videoId}/status`
            );
            if (s.data.processing_status === "completed" || s.data.processing_status === "failed") {
              return s.data;
            }
          }
          return null;
        };
        const status = await pollStatus();
        if (status && status.processing_status === "completed") {
          setNotice(`Processing complete: ${status.frames_processed} frames extracted and indexed.`);
        } else if (status && status.processing_status === "failed") {
          setError(`Processing failed: ${status.error_message || "unknown error"}`);
        } else {
          setError("Processing timed out. Check the video status later.");
        }
      } else if (res.data?.frames_processed != null) {
        setNotice(
          `Processing complete: ${res.data.frames_processed} frames extracted and indexed with the ${res.data.vision_provider} vision provider.`
        );
      }
      await loadFrames({ scope: "video", id: videoId }, false);
      await loadVideos();
    } catch (e) {
      setError(errorMessage(e, "Video processing failed"));
    } finally {
      setBusy(false);
    }
  };

  const loadFrames = async (target: FrameScope, append = false) => {
    if (append) setLoadingMoreFrames(true);
    try {
      const offset = append ? frames.length : 0;
      // Never mix video_id and session_id in the same request: the backend
      // ANDs them, so a stale selectedVideo would hide image-upload frames.
      const res = await api.get<Frame[]>("/frames", {
        params: {
          ...(target.scope === "video"
            ? { video_id: target.id }
            : { session_id: target.id }),
          limit: 60,
          offset,
        },
      });
      setFrames((prev) => (append ? [...prev, ...res.data] : res.data));
      setFrameScope(target);
      setHasMoreFrames(res.data.length === 60);
    } catch (e) {
      setError(errorMessage(e, "Failed to load frames"));
    } finally {
      if (append) setLoadingMoreFrames(false);
    }
  };

  const uploadImage = async (file: File) => {
    if (!sessionId) {
      setError("Select a monitoring session first.");
      return;
    }
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("session_id", sessionId);
      const res = await api.post("/videos/upload-image", form, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setNotice(
        `Image analyzed (provider: ${res.data.provider}, simulated: ${res.data.simulated}). Frame stored and indexed.`
      );
      // F-08: clear the selected video and show session-scoped frames so the
      // newly analyzed image is visible even when a video was selected before.
      setSelectedVideo(null);
      await loadFrames({ scope: "session", id: sessionId }, false);
      await loadVideos();
    } catch (e) {
      setError(errorMessage(e, "Image analysis failed"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Video Analysis"
        description="Upload a video or analyze a single image, then inspect indexed frames. Demo footage is not live surveillance; the default provider is a local OpenCV heuristic, not a VLM. Labels are coarse visual cues with no confidence score or real-world certainty."
      />

      {error && <div className="mb-4"><ErrorBanner message={error} onDismiss={() => setError(null)} /></div>}
      {notice && (
        <div className="mb-4 rounded-xl border border-green-100 bg-green-50 px-4 py-3 text-sm text-green-700">
          <CheckCircle2 className="mr-1.5 inline h-4 w-4" />
          {notice}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Upload & processing */}
        <div className="space-y-6">
          <div className="card p-6">
            <h2 className="font-display text-xl font-semibold">Upload & process</h2>
            <label className="mt-3 block text-sm font-medium text-ink-700">Monitoring session</label>
            <select
              className="input mt-1.5"
              value={sessionId}
              onChange={(e) => setSessionId(e.target.value)}
            >
              {sessions.length === 0 && <option value="">No sessions yet</option>}
              {sessions.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} ({s.status})
                </option>
              ))}
            </select>

            <label className="mt-4 block text-sm font-medium text-ink-700">
              Sampling interval (seconds per frame)
            </label>
            <input
              className="input mt-1.5"
              type="number"
              min="0.5"
              max="60"
              step="0.5"
              value={interval}
              onChange={(e) => {
                setIntervalSec(e.target.value);
                setIntervalError(null);
              }}
            />
            {intervalError ? (
              <p className="mt-1 text-[11px] font-medium text-danger">{intervalError}</p>
            ) : (
              <p className="mt-1 text-[11px] text-ink-400">
                Between 0.5 and 60 seconds. One frame per interval; preserves original video timestamps.
              </p>
            )}

            <input
              ref={fileRef}
              type="file"
              accept="video/*"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) uploadVideo(f);
                e.target.value = "";
              }}
            />
            <button
              className="btn-primary mt-4 w-full"
              disabled={busy || !sessionId}
              onClick={() => fileRef.current?.click()}
            >
              <Upload className="h-4 w-4" /> Upload video
            </button>

            <input
              ref={imageRef}
              type="file"
              accept="image/*"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) uploadImage(f);
                e.target.value = "";
              }}
            />
            <button
              className="btn-ghost mt-2 w-full"
              disabled={busy || !sessionId}
              onClick={() => imageRef.current?.click()}
            >
              <ImagePlus className="h-4 w-4" /> Analyze single image
            </button>
          </div>

          <div className="card p-6">
            <h2 className="font-display text-xl font-semibold">Videos</h2>
            {videos.length === 0 ? (
              <p className="mt-3 text-sm text-ink-400">No videos processed yet in this session.</p>
            ) : (
              <ul className="mt-3 space-y-2">
                {videos.map((v) => (
                  <li
                    key={v.id}
                    className={`rounded-xl border p-3 transition-colors ${
                      selectedVideo?.id === v.id
                        ? "border-brand-300 bg-brand-50/50"
                        : "border-line bg-white"
                    }`}
                  >
                    <button
                      className="flex w-full items-start gap-3 text-left"
                      onClick={() => {
                        setSelectedVideo(v);
                        loadFrames({ scope: "video", id: v.id }, false);
                      }}
                    >
                      <FileVideo className="mt-0.5 h-4 w-4 text-brand-600" />
                      <span className="flex-1">
                        <span className="block text-sm font-medium text-ink-900">{v.filename}</span>
                        <span className="block text-xs text-ink-400">
                          {v.frames_processed} frames · {v.processing_status}
                        </span>
                      </span>
                    </button>
                    <div className="mt-2 flex items-center justify-between">
                      <StatusDot status={v.processing_status} />
                      <button
                        className="text-xs font-medium text-brand-600 hover:text-brand-800"
                        disabled={busy || v.processing_status === "processing"}
                        onClick={() => processVideo(v.id)}
                      >
                        {v.processing_status === "completed" ? "Reprocess" : "Process"}
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        {/* Extracted frames */}
        <div className="card p-6 lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-xl font-semibold">Extracted frames</h2>
            {frames.length > 0 && <Badge tone="brand"><Layers className="h-3.5 w-3.5" /> {frames.length} indexed</Badge>}
          </div>
          {busy && <div className="mt-4"><LoadingState label="Processing video and analyzing frames…" /></div>}
          {!busy && frames.length === 0 ? (
            <div className="mt-4">
              <EmptyState
                icon={<Play className="h-8 w-8" />}
                title="No frames yet"
                description="Upload a video (or use the Demo Scenarios page for simulated frame scenarios) to see extracted, analyzed and indexed frames."
              />
            </div>
          ) : (
            <Fragment>
            <div className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-3">
              {frames.map((f) => (
                <div key={f.id} className="overflow-hidden rounded-xl border border-line bg-white">
                  <FrameImage
                    frameId={f.id}
                    alt={`Frame ${f.frame_number}`}
                    className="aspect-video w-full object-cover"
                  />
                  <div className="p-3">
                    <p className="line-clamp-2 text-xs leading-relaxed text-ink-700">{f.caption}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      <Badge tone="neutral">#{f.frame_number}</Badge>
                      <Badge tone="info">{formatLocalTime(f.timestamp)}</Badge>
                      {f.location && <Badge tone="brand">{f.location}</Badge>}
                    </div>
                    {f.objects.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {f.objects.map((o) => (
                          <span key={o.id} className="rounded-md bg-ink-300/15 px-2 py-0.5 text-[11px] text-ink-700">
                            {o.description}
                          </span>
                        ))}
                      </div>
                    )}
                    {f.metadata?.simulated && (
                      <p className="mt-1.5 text-[10px] font-medium text-amber-600">SIMULATED observation</p>
                    )}
                  </div>
                </div>
              ))}
            </div>
            {/* UX-07 fix: load more frames beyond the initial 60-frame cap */}
            {hasMoreFrames && (
              <div className="mt-4">
                <button
                  className="btn-ghost w-full"
                  onClick={() => frameScope && loadFrames(frameScope, true)}
                  disabled={loadingMoreFrames}
                >
                  {loadingMoreFrames ? "Loading…" : "Load more frames"}
                </button>
              </div>
              )}
            </Fragment>
          )}
        </div>
      </div>
    </div>
  );
}
