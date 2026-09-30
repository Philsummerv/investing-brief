import { describe, expect, it } from "vitest";
import {
  addDays,
  archiveRange,
  archiveRows,
  briefDayState,
  isBriefViewable,
  isWeekend,
  nextWeekdayAfter,
  type ArchiveDay,
  type BriefMeta,
} from "@/lib/brief-state";

const passed: BriefMeta = { status: "delivered", review_status: "passed", release_action: null };
const flagged: BriefMeta = { status: "draft", review_status: "flagged", release_action: null };

describe("isBriefViewable", () => {
  it("shows passed or rewritten briefs that are ready or delivered", () => {
    expect(isBriefViewable(passed)).toBe(true);
    expect(isBriefViewable({ ...passed, status: "ready", review_status: "rewritten" })).toBe(true);
  });

  it("never shows flagged, discarded, failed or unreviewed content", () => {
    expect(isBriefViewable(flagged)).toBe(false);
    expect(isBriefViewable({ ...flagged, status: "skipped", release_action: "discard" })).toBe(false);
    expect(isBriefViewable({ ...passed, status: "failed" })).toBe(false);
    expect(isBriefViewable({ status: "ready", review_status: "pending", release_action: null })).toBe(false);
    // status alone isn't enough for a flagged brief without a release
    expect(isBriefViewable({ status: "ready", review_status: "flagged", release_action: null })).toBe(false);
  });

  it("shows a flagged brief after an admin release", () => {
    expect(isBriefViewable({ status: "ready", review_status: "flagged", release_action: "release" })).toBe(true);
  });
});

describe("date helpers", () => {
  it("knows weekends and the next weekday", () => {
    expect(isWeekend("2026-09-19")).toBe(true); // Saturday
    expect(isWeekend("2026-09-16")).toBe(false); // Wednesday
    expect(nextWeekdayAfter("2026-09-16")).toBe("2026-09-17");
    expect(nextWeekdayAfter("2026-09-18")).toBe("2026-09-21"); // Fri -> Mon
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
  });
});

describe("briefDayState", () => {
  const today = "2026-09-16";

  it("available", () => {
    expect(briefDayState({ date: today, today, localTime: "09:00", brief: passed }).kind).toBe("available");
  });

  it("held for quality check, and whether it may still arrive before noon", () => {
    expect(briefDayState({ date: today, today, localTime: "09:00", brief: flagged })).toEqual({
      kind: "held",
      mayStillArrive: true,
    });
    expect(briefDayState({ date: today, today, localTime: "12:00", brief: flagged })).toEqual({
      kind: "held",
      mayStillArrive: false,
    });
    expect(briefDayState({ date: "2026-09-15", today, localTime: "09:00", brief: flagged })).toEqual({
      kind: "held",
      mayStillArrive: false,
    });
    const discarded: BriefMeta = { status: "skipped", review_status: "flagged", release_action: "discard" };
    expect(briefDayState({ date: today, today, localTime: "09:00", brief: discarded })).toEqual({
      kind: "held",
      mayStillArrive: false,
    });
  });

  it("pending while today's brief is still being reviewed or hasn't been written", () => {
    const inReview: BriefMeta = { status: "draft", review_status: "pending", release_action: null };
    expect(briefDayState({ date: today, today, localTime: "06:00", brief: inReview }).kind).toBe("pending");
    expect(briefDayState({ date: today, today, localTime: "06:00", brief: null }).kind).toBe("pending");
  });

  it("market closed, future, and none", () => {
    expect(briefDayState({ date: "2026-09-19", today: "2026-09-19", localTime: "09:00", brief: null }).kind).toBe(
      "market_closed",
    );
    expect(briefDayState({ date: "2026-09-13", today, localTime: "09:00", brief: null }).kind).toBe("market_closed");
    expect(briefDayState({ date: "2026-09-17", today, localTime: "09:00", brief: null }).kind).toBe("future");
    expect(briefDayState({ date: "2026-09-14", today, localTime: "09:00", brief: null }).kind).toBe("none");
  });
});

// Arch §16 row 19: the archive is built from brief_day_states() metadata, since RLS hides held rows.
describe("archiveRange", () => {
  it("covers the last 365 days up to today, within brief_day_states' 400-day limit", () => {
    expect(archiveRange("2026-09-16")).toEqual({ p_from: "2025-09-16", p_to: "2026-09-16" });
  });
});

describe("archiveRows", () => {
  const today = "2026-09-16";
  const day = (date: string, meta: BriefMeta): ArchiveDay => ({ id: `b-${date}`, date, ...meta });
  const released: BriefMeta = { status: "ready", review_status: "flagged", release_action: "release" };
  const discarded: BriefMeta = { status: "skipped", review_status: "flagged", release_action: "discard" };
  const inReview: BriefMeta = { status: "draft", review_status: "pending", release_action: null };

  it("labels each day and lists newest first", () => {
    const rows = archiveRows(
      [
        day("2026-09-10", passed),
        day("2026-09-15", discarded),
        day("2026-09-14", released),
        day("2026-09-11", flagged),
        day("2026-09-16", flagged),
      ],
      today,
      "09:00",
    );
    expect(rows.map((r) => [r.date, r.kind])).toEqual([
      ["2026-09-16", "delayed"], // flagged today before noon: may still be released
      ["2026-09-15", "unavailable"],
      ["2026-09-14", "available"], // released after a hold
      ["2026-09-11", "unavailable"], // flagged on a past day: held for good
      ["2026-09-10", "available"],
    ]);
  });

  it("turns today's flagged brief from delayed to unavailable at noon", () => {
    expect(archiveRows([day(today, flagged)], today, "12:00").map((r) => r.kind)).toEqual(["unavailable"]);
  });

  it("doesn't list today's brief while it is still in review, but shows a past one as unavailable", () => {
    expect(archiveRows([day(today, inReview)], today, "06:30")).toEqual([]);
    expect(archiveRows([day("2026-09-15", inReview)], today, "06:30").map((r) => r.kind)).toEqual(["unavailable"]);
  });

  it("keeps the row's own fields (id, date, delay notice marker)", () => {
    const row = { ...day("2026-09-15", passed), delay_notice_sent_at: null };
    expect(archiveRows([row], today, "09:00")).toEqual([{ ...row, kind: "available" }]);
  });

  it("is empty for no days", () => {
    expect(archiveRows([], today, "09:00")).toEqual([]);
  });
});
