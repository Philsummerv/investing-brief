import type { BriefRow } from "@/lib/database.types";

// What the web app shows for a brief date (docs/front-end-spec.md §4.4, §11.4; CONTRACTS #brief-release).
// Pure functions so the states can be unit tested.

export type BriefMeta = Pick<BriefRow, "status" | "review_status" | "release_action">;

/**
 * Same rule the deliverer uses: ready/delivered and either passed review, or flagged and released.
 * Anything else (flagged, discarded, failed, still in review) must never have its content shown.
 */
export function isBriefViewable(b: BriefMeta): boolean {
  if (b.status !== "ready" && b.status !== "delivered") return false;
  if (b.review_status === "passed" || b.review_status === "rewritten") return true;
  return b.review_status === "flagged" && b.release_action === "release";
}

export type BriefDayState =
  | { kind: "available" }
  | { kind: "held"; mayStillArrive: boolean } // quality check held it back
  | { kind: "pending" } // today, not ready yet
  | { kind: "market_closed" } // weekend, no brief
  | { kind: "future" }
  | { kind: "none" }; // past trading day with no brief (holiday, or before the account had holdings)

/** 0 = Sunday … 6 = Saturday, for a YYYY-MM-DD date without timezone shifts. */
export function weekdayOf(isoDate: string): number {
  return new Date(`${isoDate}T12:00:00Z`).getUTCDay();
}

export function isWeekend(isoDate: string): boolean {
  const d = weekdayOf(isoDate);
  return d === 0 || d === 6;
}

export function addDays(isoDate: string, days: number): string {
  const d = new Date(`${isoDate}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

/** Next Monday–Friday strictly after `isoDate` (market holidays aren't known to the web app). */
export function nextWeekdayAfter(isoDate: string): string {
  let d = addDays(isoDate, 1);
  while (isWeekend(d)) d = addDays(d, 1);
  return d;
}

export function briefDayState(input: {
  date: string;
  today: string;
  /** User-local "HH:MM" right now. */
  localTime: string;
  brief: BriefMeta | null;
}): BriefDayState {
  const { date, today, localTime, brief } = input;
  if (brief && isBriefViewable(brief)) return { kind: "available" };

  if (brief) {
    const inReview = brief.status === "draft" && brief.review_status === "pending";
    if (inReview && date === today) return { kind: "pending" };
    // A flagged brief can still be released before 12:00 user-local on its own date (CONTRACTS #brief-release).
    const releasable =
      brief.review_status === "flagged" && brief.release_action === null && date === today && localTime < "12:00";
    return { kind: "held", mayStillArrive: releasable };
  }

  if (date > today) return { kind: "future" };
  if (isWeekend(date)) return { kind: "market_closed" };
  if (date === today) return { kind: "pending" };
  return { kind: "none" };
}

// ---------------------------------------------------------------------------
// Archive (arch §16 row 19). Day metadata comes from `brief_day_states(p_from, p_to)`, which returns every
// brief day of the caller (including held and in-review days) without content. A plain `briefs` select
// only returns viewable rows under RLS (CONTRACTS #brief-visibility).
// ---------------------------------------------------------------------------

/** How far back the archive looks. `brief_day_states` accepts ranges of up to 400 days. */
export const ARCHIVE_DAYS = 365;

/** `brief_day_states` arguments for the archive: the last ARCHIVE_DAYS days up to and including today. */
export function archiveRange(today: string): { p_from: string; p_to: string } {
  return { p_from: addDays(today, -ARCHIVE_DAYS), p_to: today };
}

/** available: link with the brief title; delayed: held but may still arrive today; unavailable: held for good. */
export type ArchiveRowKind = "available" | "delayed" | "unavailable";

export type ArchiveDay = BriefMeta & { id: string; date: string };

/**
 * Archive rows from day metadata, newest first. Today's brief that is still being written or reviewed
 * isn't listed yet; every other day is either a brief, "Delayed" (front-end-spec §11.4), or "Unavailable".
 */
export function archiveRows<T extends ArchiveDay>(
  days: readonly T[],
  today: string,
  localTime: string,
): (T & { kind: ArchiveRowKind })[] {
  const rows: (T & { kind: ArchiveRowKind })[] = [];
  for (const day of days) {
    const state = briefDayState({ date: day.date, today, localTime, brief: day });
    // "pending" is today's brief in review: not listed until it has an outcome.
    if (state.kind !== "available" && state.kind !== "held") continue;
    const kind: ArchiveRowKind =
      state.kind === "available" ? "available" : state.mayStillArrive ? "delayed" : "unavailable";
    rows.push({ ...day, kind });
  }
  return rows.sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0));
}
