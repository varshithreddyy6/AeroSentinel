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
