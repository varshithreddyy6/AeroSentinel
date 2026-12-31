/**
 * API datetimes are stored in SQLite as naive UTC values. Explicitly interpret
 * those values as UTC before formatting them in the viewer's local timezone.
 * Offset-qualified timestamps continue to honor their supplied offset.
 */
export function parseUtcTimestamp(value: string | null | undefined): Date | null {
  if (!value) return null;
  const hasZone = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(value);
  const parsed = new Date(hasZone ? value : `${value}Z`);
  return Number.isFinite(parsed.getTime()) ? parsed : null;
}

export function formatLocalTimestamp(value: string | null | undefined): string {
  const parsed = parseUtcTimestamp(value);
  return parsed ? parsed.toLocaleString() : "—";
}

export function formatLocalTime(
  value: string | null | undefined,
  options?: Intl.DateTimeFormatOptions
): string {
  const parsed = parseUtcTimestamp(value);
  return parsed ? parsed.toLocaleTimeString(undefined, options) : "—";
}


/** Format a timestamp as an explicit UTC clock for provenance/debug displays. */
export function formatUtcTime(value: string | null | undefined): string {
  const parsed = parseUtcTimestamp(value);
  return parsed
    ? `${parsed.toLocaleTimeString("en-GB", { timeZone: "UTC", hour12: false })} UTC`
    : "—";
}

/** Short label for the viewer's timezone (e.g. "IST", "GMT+5:30", "UTC"). */
export function localZoneLabel(): string {
  try {
    const parts = new Intl.DateTimeFormat(undefined, { timeZoneName: "short" }).formatToParts(new Date());
    return parts.find((p) => p.type === "timeZoneName")?.value
      || Intl.DateTimeFormat().resolvedOptions().timeZone;
  } catch {
    return Intl.DateTimeFormat().resolvedOptions().timeZone;
  }
}

/** Local timestamp with an explicit zone label, so a rule window such as
 * 22:00–06:00 (property-local) cannot be misread against a bare clock. */
export function formatZonedTimestamp(value: string | null | undefined): string {
  const parsed = parseUtcTimestamp(value);
  return parsed ? `${parsed.toLocaleString()} (${localZoneLabel()})` : "—";
}
