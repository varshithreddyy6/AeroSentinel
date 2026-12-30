import type { PatrolTimeline } from "../types/api";
import { parseUtcTimestamp } from "./dates";

/**
 * Session start is the mission T+0 origin. Source-video frames may contain
 * earlier wall-clock timestamps than the session itself; using the earliest
 * evidence timestamp can make a short replay display an hour-long mission.
 * Fall back to earliest evidence only for legacy timelines with no start time.
 */
export function getMissionClockOriginMs(
  timeline: Pick<PatrolTimeline, "start_time" | "frames" | "telemetry" | "events">
): number | null {
  if (timeline.start_time) {
    const sessionStart = parseUtcTimestamp(timeline.start_time)?.getTime();
    if (sessionStart !== undefined && sessionStart !== null) return sessionStart;
  }

  const values = [
    ...timeline.frames.map((frame) => frame.timestamp),
    ...timeline.telemetry.map((record) => record.timestamp),
    ...timeline.events.map((event) => event.start_time),
  ];
  const timestamps = values
    .filter((value): value is string => Boolean(value))
    .map((value) => parseUtcTimestamp(value)?.getTime())
    .filter((value): value is number => value !== undefined && value !== null);

  return timestamps.length ? Math.min(...timestamps) : null;
}

/** Format a stored timestamp as elapsed session time, never Unix epoch time. */
export function formatMissionClock(
  timestamp: string | null | undefined,
  originMs: number | null
): string {
  if (!timestamp || originMs === null) return "—";
  const timestampMs = parseUtcTimestamp(timestamp)?.getTime();
  if (timestampMs === undefined || timestampMs === null) return "—";

  // Historical source-video timestamps can precede this session. They map to
  // the start of this replay rather than displaying a negative or huge T+ time.
  const elapsedSeconds = Math.max(0, Math.floor((timestampMs - originMs) / 1000));
  const hours = Math.floor(elapsedSeconds / 3600);
  const minutes = Math.floor((elapsedSeconds % 3600) / 60);
  const seconds = elapsedSeconds % 60;
  const clock = `${hours > 0 ? `${hours}:` : ""}${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
  return `T+${clock}`;
}
