import { describe, expect, it } from "vitest";
import { addDays, briefDayState, isBriefViewable, isWeekend, nextWeekdayAfter, type BriefMeta } from "@/lib/brief-state";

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
