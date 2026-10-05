import { describe, expect, it } from "vitest";
import { parseBriefContent, publishedLabel } from "@/lib/brief";

// Story 4.12: publication dates on brief items and dashboard headlines.

describe("publishedLabel", () => {
  it("formats timestamps in US Eastern time and dates as written", () => {
    expect(publishedLabel("2026-10-02T14:30:00Z")).toEqual({ text: "Oct 2", dateTime: "2026-10-02T14:30:00.000Z" });
    // No offset: treated as UTC (QA nit), and <time dateTime> always gets a valid ISO string.
    expect(publishedLabel("2026-10-03T02:00:00")).toEqual({ text: "Oct 2", dateTime: "2026-10-03T02:00:00.000Z" });
    expect(publishedLabel("2026-10-02T09:00:00-04:00")?.dateTime).toBe("2026-10-02T13:00:00.000Z");
    expect(publishedLabel("2026-09-15")?.dateTime).toBe("2026-09-15");
    // 01:00 UTC on Oct 3 is still Oct 2 in New York.
    expect(publishedLabel("2026-10-03T01:00:00+00:00")?.text).toBe("Oct 2");
    expect(publishedLabel("2026-09-15")?.text).toBe("Sep 15");
  });

  it("gives nothing for missing or unreadable values", () => {
    expect(publishedLabel(null)).toBeNull();
    expect(publishedLabel("")).toBeNull();
    expect(publishedLabel("yesterday")).toBeNull();
  });
});

describe("brief items carry published_at", () => {
  const brief = (published?: unknown) =>
    parseBriefContent(
      {
        title: "t", intro: "", market: null, quiet_holdings: [], upcoming: [], learning_note: null, sms_text: "",
        items: [{ symbol: "AAPL", headline: "h", body: "b", relevance_to_goals: "", materiality: 3, source_urls: ["https://www.reuters.com/x"],
                  ...(published === undefined ? {} : { published_at: published }) }],
        holdings: [{ symbol: "AAPL", materiality: 3, coverage: "full", fundamentals: null,
                     sections: { company: [{ headline: "h", summary: "s", importance: 3, category: "news", link_to_company: "",
                                             attribution: "", source_urls: [], ...(published === undefined ? {} : { published_at: published }) }],
                                 sector: [], macro: [], commentary: [] } }],
      },
      "format_only",
    )!;

  it("reads the date when present", () => {
    const b = brief("2026-10-02T14:30:00Z");
    expect(b.items[0].published_at).toBe("2026-10-02T14:30:00Z");
    expect(b.holdings[0].sections.company[0].published_at).toBe("2026-10-02T14:30:00Z");
  });

  it("treats older briefs without the field, or a bad value, as no date", () => {
    expect(brief().items[0].published_at).toBeNull();
    expect(brief().holdings[0].sections.company[0].published_at).toBeNull();
    expect(brief(42).items[0].published_at).toBeNull();
  });
});
