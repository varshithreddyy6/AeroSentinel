import { describe, expect, it } from "vitest";
import type { PatrolTimeline } from "../types/api";
import { formatMissionClock, getMissionClockOriginMs } from "../utils/missionClock";
import { formatUtcTime } from "../utils/dates";

describe("Mission Control clock", () => {
  it("uses the session start as T+0 even when source video is older", () => {
    const timeline = {
      start_time: "2026-12-02T06:45:50.000Z",
      frames: [
        { timestamp: "2026-12-02T05:30:42.000Z" },
        { timestamp: "2026-12-02T06:47:15.000Z" },
      ],
      telemetry: [{ timestamp: "2026-12-02T06:45:55.000Z" }],
      events: [{ start_time: "2026-12-02T05:59:45.000Z" }],
    } as unknown as Pick<PatrolTimeline, "start_time" | "frames" | "telemetry" | "events">;

    const origin = getMissionClockOriginMs(timeline);

    expect(origin).toBe(Date.parse("2026-12-02T06:45:50.000Z"));
    expect(formatMissionClock("2026-12-02T06:47:15.000Z", origin)).toBe("T+01:25");
    expect(formatMissionClock("2026-12-02T05:30:42.000Z", origin)).toBe("T+00:00");
  });

  it("falls back to the earliest evidence for a legacy timeline without session start", () => {
    const timeline = {
      start_time: null,
      frames: [{ timestamp: "2026-12-02T06:02:07.000Z" }],
      telemetry: [{ timestamp: "2026-12-02T06:00:15.000Z" }],
      events: [{ start_time: "2026-12-02T05:59:45.000Z" }],
    } as unknown as Pick<PatrolTimeline, "start_time" | "frames" | "telemetry" | "events">;
    const origin = getMissionClockOriginMs(timeline);
    expect(origin).toBe(Date.parse("2026-12-02T05:59:45.000Z"));
    expect(formatMissionClock("2026-12-02T06:02:07.000Z", origin)).toBe("T+02:22");
  });

  it("treats naive API datetimes consistently as UTC", () => {
    const timeline = {
      start_time: "2026-12-02T06:45:50.000",
      frames: [{ timestamp: "2026-12-02T06:47:15.000" }],
      telemetry: [],
      events: [],
    } as unknown as Pick<PatrolTimeline, "start_time" | "frames" | "telemetry" | "events">;
    const origin = getMissionClockOriginMs(timeline);
    expect(origin).toBe(Date.parse("2026-12-02T06:45:50.000Z"));
    expect(formatMissionClock("2026-12-02T06:47:15.000", origin)).toBe("T+01:25");
  });

  it("keeps the captured walkthrough clock at session T+0 despite older source frames", () => {
    const timeline = {
      start_time: "2026-12-24T06:45:50.235867",
      frames: [
        { timestamp: "2026-12-24T05:30:00.000000" },
        { timestamp: "2026-12-24T06:48:13.664966" },
      ],
      telemetry: [{ timestamp: "2026-12-24T06:45:50.245297" }],
      events: [],
    } as unknown as Pick<PatrolTimeline, "start_time" | "frames" | "telemetry" | "events">;
    const origin = getMissionClockOriginMs(timeline);

    expect(origin).toBe(Date.parse("2026-12-24T06:45:50.235867Z"));
    expect(formatMissionClock("2026-12-24T05:30:00.000000", origin)).toBe("T+00:00");
    expect(formatMissionClock("2026-12-24T06:45:50.245297", origin)).toBe("T+00:00");
    expect(formatMissionClock("2026-12-24T06:48:13.664966", origin)).toBe("T+02:23");
  });

  it("formats API times as UTC without local-time ambiguity", () => {
    expect(formatUtcTime("2026-12-24T06:45:50.000000")).toBe("06:45:50 UTC");
    expect(formatUtcTime("not-a-time")).toBe("—");
  });

  it("handles missing or malformed timestamps safely", () => {
    expect(formatMissionClock(undefined, null)).toBe("—");
    expect(formatMissionClock("not-a-time", Date.now())).toBe("—");
  });
});
