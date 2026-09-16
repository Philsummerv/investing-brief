/** The user's local calendar date (YYYY-MM-DD) in an IANA timezone. Falls back to America/New_York. */
export function localDate(timezone: string | null | undefined, now: Date = new Date()): string {
  const format = (tz: string) =>
    new Intl.DateTimeFormat("en-CA", {
      timeZone: tz,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).format(now);
  try {
    return format(timezone || "America/New_York");
  } catch {
    return format("America/New_York");
  }
}

/** The user's local wall-clock time as "HH:MM" (24h). Falls back to America/New_York. */
export function localTime(timezone: string | null | undefined, now: Date = new Date()): string {
  const format = (tz: string) => {
    const parts = new Intl.DateTimeFormat("en-US", {
      timeZone: tz,
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    }).formatToParts(now);
    const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "00";
    return `${get("hour")}:${get("minute")}`;
  };
  try {
    return format(timezone || "America/New_York");
  } catch {
    return format("America/New_York");
  }
}

/** Generic short zone name, e.g. "ET" or "PT" (falls back to the IANA name). */
export function timezoneLabel(timezone: string, now: Date = new Date()): string {
  try {
    const part = new Intl.DateTimeFormat("en-US", { timeZone: timezone, timeZoneName: "shortGeneric" })
      .formatToParts(now)
      .find((p) => p.type === "timeZoneName");
    return part?.value ?? timezone.replace(/_/g, " ");
  } catch {
    return timezone.replace(/_/g, " ");
  }
}

export function isValidTimezone(tz: string): boolean {
  if (!tz) return false;
  try {
    new Intl.DateTimeFormat("en-US", { timeZone: tz });
    return true;
  } catch {
    return false;
  }
}

export function isIsoDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const d = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === value;
}

/** "2026-09-16" -> "Wednesday, September 16, 2026" (date-only, no timezone shift). */
export function formatLongDate(isoDate: string): string {
  return new Intl.DateTimeFormat("en-US", {
    timeZone: "UTC",
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  }).format(new Date(`${isoDate}T12:00:00Z`));
}

/** "2026-09-16" -> "Wed, Sep 16". */
export function formatShortDate(isoDate: string): string {
  return new Intl.DateTimeFormat("en-US", {
    timeZone: "UTC",
    weekday: "short",
    month: "short",
    day: "numeric",
  }).format(new Date(`${isoDate}T12:00:00Z`));
}
