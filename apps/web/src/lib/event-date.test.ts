import { describe, expect, it } from "vitest";
import { type EventDate, itemDateLabel, parseBriefContent } from "@/lib/brief";

// Story 4.13: when the company says the event happened or was announced, on brief items and dashboard headlines.

const ev = (value: string, precision: EventDate["precision"], kind: EventDate["kind"]): EventDate => ({
  value,
  precision,
  kind,
});
const AS_OF = "2026-10-05";

describe("itemDateLabel", () => {
  it("shows the event date with as much detail as we have", () => {
    expect(itemDateLabel({ event_date: ev("2026-10-02", "day", "occurred") }, AS_OF)?.primary).toEqual({
      text: "Happened Oct 2",
      dateTime: "2026-10-02",
      srPrefix: "",
    });
    expect(itemDateLabel({ event_date: ev("2026-09", "month", "occurred") }, AS_OF)?.primary.text).toBe(
      "Happened Sep 2026",
    );
    expect(itemDateLabel({ event_date: ev("2026-09", "month", "occurred") }, AS_OF)?.primary.dateTime).toBe("2026-09");
    const results = itemDateLabel({ event_date: ev("2026-Q3", "quarter", "reported") }, AS_OF)?.primary;
    expect(results).toEqual({ text: "Q3 2026 results", dateTime: null, srPrefix: "" });
    expect(itemDateLabel({ event_date: ev("2026-Q3", "quarter", "announced") }, AS_OF)?.primary.text).toBe(
      "Announced Q3 2026",
    );
    expect(itemDateLabel({ event_date: ev("2026-10-21", "day", "scheduled") }, AS_OF)?.primary.text).toBe(
      "Scheduled Oct 21",
    );
    expect(itemDateLabel({ event_date: ev("2026-10-01", "day", "reported") }, AS_OF)?.primary.text).toBe(
      "Reported Oct 1",
    );
  });

  it("adds the year to a day from another year", () => {
    expect(itemDateLabel({ event_date: ev("2025-12-18", "day", "announced") }, "2026-01-05")?.primary.text).toBe(
      "Announced Dec 18, 2025",
    );
    // Without the brief's date we can't tell, so no year.
    expect(itemDateLabel({ event_date: ev("2025-12-18", "day", "announced") })?.primary.text).toBe("Announced Dec 18");
  });

  it("shows the publication date second only when it falls outside the event date", () => {
    // The INFQ case: a Sept 24 filing, reported in an Oct 2 story.
    const infq = itemDateLabel(
      { event_date: ev("2026-09-24", "day", "announced"), published_at: "2026-10-02T14:30:00Z" },
      AS_OF,
    );
    expect(infq?.primary.text).toBe("Announced Sep 24");
    expect(infq?.secondary).toEqual({ text: "Published Oct 2", dateTime: "2026-10-02T14:30:00.000Z" });
    expect(infq?.older).toBe(true); // 11 days before the brief

    // Same day (in Eastern time: 01:00 UTC on Oct 3 is still Oct 2 in New York): no second date.
    const same = itemDateLabel(
      { event_date: ev("2026-10-02", "day", "announced"), published_at: "2026-10-03T01:00:00+00:00" },
      AS_OF,
    );
    expect(same?.secondary).toBeNull();
    // Inside the month or quarter: no second date.
    expect(
      itemDateLabel({ event_date: ev("2026-09", "month", "occurred"), published_at: "2026-09-30" }, AS_OF)?.secondary,
    ).toBeNull();
    expect(
      itemDateLabel({ event_date: ev("2026-Q3", "quarter", "reported"), published_at: "2026-10-01" }, AS_OF)?.secondary
        ?.text,
    ).toBe("Published Oct 1");
  });

  it("flags events more than a week older than the brief, never scheduled ones", () => {
    const older = (value: string, precision: EventDate["precision"], kind: EventDate["kind"] = "announced") =>
      itemDateLabel({ event_date: ev(value, precision, kind) }, AS_OF)?.older;
    expect(older("2026-09-28", "day")).toBe(false); // exactly 7 days
    expect(older("2026-09-27", "day")).toBe(true); // 8 days
    expect(older("2026-09", "month")).toBe(false); // ended Sep 30, 5 days ago
    expect(older("2026-08", "month")).toBe(true);
    expect(older("2026-Q3", "quarter", "reported")).toBe(false); // ended Sep 30
    expect(older("2026-Q2", "quarter", "reported")).toBe(true);
    expect(older("2026-10-21", "day", "scheduled")).toBe(false);
    expect(itemDateLabel({ event_date: ev("2026-01-02", "day", "occurred") })?.older).toBe(false); // no brief date
  });

  it("falls back to the publication date, then to nothing", () => {
    expect(itemDateLabel({ event_date: null, published_at: "2026-10-02T14:30:00Z" }, AS_OF)).toEqual({
      primary: { text: "Oct 2", dateTime: "2026-10-02T14:30:00.000Z", srPrefix: "Published " },
      secondary: null,
      older: false,
    });
    expect(itemDateLabel({ published_at: "2026-09-20" }, AS_OF)?.older).toBe(true);
    expect(itemDateLabel({ event_date: null, published_at: null }, AS_OF)).toBeNull();
    expect(itemDateLabel({}, AS_OF)).toBeNull();
    // A value that doesn't match its precision is ignored, so the publication date is used.
    expect(
      itemDateLabel({ event_date: ev("2026-09", "day", "occurred"), published_at: "2026-10-02" }, AS_OF)?.primary.text,
    ).toBe("Oct 2");
    expect(itemDateLabel({ event_date: ev("2026-02-30", "day", "occurred") }, AS_OF)).toBeNull();
    expect(itemDateLabel({ event_date: ev("2026-13", "month", "occurred") }, AS_OF)).toBeNull();
  });
});

describe("brief items carry event_date", () => {
  const brief = (eventDate?: unknown) =>
    parseBriefContent(
      {
        title: "t", intro: "", market: null, quiet_holdings: [], upcoming: [], learning_note: null, sms_text: "",
        items: [{ symbol: "INFQ", headline: "h", body: "b", relevance_to_goals: "", materiality: 4, source_urls: [],
                  published_at: "2026-10-02", ...(eventDate === undefined ? {} : { event_date: eventDate }) }],
        holdings: [{ symbol: "INFQ", materiality: 4, coverage: "full", fundamentals: null,
                     sections: { company: [{ headline: "h", summary: "s", importance: 4, category: "news", link_to_company: "",
                                             attribution: "", source_urls: [], published_at: null,
                                             ...(eventDate === undefined ? {} : { event_date: eventDate }) }],
                                 sector: [], macro: [], commentary: [] } }],
      },
      "format_only",
    )!;

  it("reads the event date when present", () => {
    const value = ev("2026-09-24", "day", "announced");
    const b = brief(value);
    expect(b.items[0].event_date).toEqual(value);
    expect(b.holdings[0].sections.company[0].event_date).toEqual(value);
  });

  it("treats older briefs without the field, or a malformed one, as no event date", () => {
    expect(brief().items[0].event_date).toBeNull();
    expect(brief().holdings[0].sections.company[0].event_date).toBeNull();
    expect(brief({ value: "2026-09-24", precision: "week", kind: "announced" }).items[0].event_date).toBeNull();
    expect(brief("2026-09-24").items[0].event_date).toBeNull();
    expect(brief().items[0].published_at).toBe("2026-10-02"); // the rest of the item is unaffected
  });
});
