import { describe, expect, it } from "vitest";
import { hasNews, importanceLabel, keyFiguresLine, orderedSections, parseBriefContent } from "@/lib/brief";

const item = (headline: string, importance: number | null, extra: Record<string, unknown> = {}) => ({
  headline,
  summary: `${headline}.`,
  importance,
  category: "news",
  link_to_company: "",
  attribution: "",
  source_urls: ["https://www.reuters.com/x"],
  ...extra,
});

const v05 = {
  title: "Your brief for Wed, Sep 16",
  intro: "Apple had news.",
  market: { summary: "Steady.", source_urls: [] },
  items: [],
  quiet_holdings: ["MSFT"],
  upcoming: [],
  learning_note: null,
  sms_text: "x",
  email_teaser: "Something new today for AAPL.",
  holdings: [
    {
      symbol: "AAPL",
      materiality: 3,
      coverage: "full",
      fundamentals: { pe_ratio: 35.1, eps_ttm: 6.59, revenue_ttm: null, market_cap: 3.42e12, currency: "USD", as_of: "2026-09-16", source: "finnhub", url: "" },
      // Keys arrive in any order; `commentary` is absent for readers who may not see it (D20).
      sections: {
        macro: [item("Fed holds rates", 2, { link_to_company: "It issues bonds." })],
        company: [item("Expands buyback", 3), item("Filed 8-K", null)],
        sector: [],
      },
    },
    { symbol: "MSFT", materiality: 0, coverage: "quiet", fundamentals: null, sections: { company: [], sector: [], macro: [] } },
  ],
};

describe("four-section briefs (PRD v0.5)", () => {
  it("parses holdings and keeps the fixed section order, hiding missing commentary", () => {
    const brief = parseBriefContent(v05, "format_only");
    expect(brief?.email_teaser).toBe("Something new today for AAPL.");
    const [aapl, msft] = brief!.holdings;
    expect(orderedSections(aapl).map((s) => s.title)).toEqual(["Company", "Sector & industry", "Macro & policy"]);
    expect(orderedSections(aapl)[1].items).toEqual([]); // rendered "Nothing new"
    expect(hasNews(aapl)).toBe(true);
    expect(hasNews(msft)).toBe(false);
  });

  it("shows commentary as the fourth section when the key is present", () => {
    const withCommentary = structuredClone(v05);
    (withCommentary.holdings[0].sections as Record<string, unknown[]>).commentary = [
      item("Analyst upgrade", 5, { attribution: "MarketWatch" }),
    ];
    const aapl = parseBriefContent(withCommentary, "format_only")!.holdings[0];
    expect(orderedSections(aapl).map((s) => s.key)).toEqual(["company", "sector", "macro", "commentary"]);
    expect(orderedSections(aapl)[3].items[0].attribution).toBe("MarketWatch");
  });

  it("labels importance as neutral text, and unrated or invalid ratings with the D21 wording", () => {
    expect(importanceLabel(4)).toBe("Importance 4/5");
    expect(importanceLabel(null)).toBe("Unable to determine accurate importance rating");
    const odd = structuredClone(v05);
    odd.holdings[0].sections.company[0].importance = 9;
    expect(parseBriefContent(odd, "format_only")!.holdings[0].sections.company[0].importance).toBeNull();
  });

  it("formats the key figures line with its as-of date and source", () => {
    const aapl = parseBriefContent(v05, "format_only")!.holdings[0];
    expect(keyFiguresLine(aapl.fundamentals)).toBe(
      "P/E 35.1 · EPS (12 months) $6.59 · Market cap $3.42T (as of 2026-09-16, source: finnhub)",
    );
    expect(keyFiguresLine(null)).toBeNull();
  });

  it("reads older briefs without holdings", () => {
    const legacy: Record<string, unknown> = { ...v05 };
    delete legacy.email_teaser;
    delete legacy.holdings;
    const brief = parseBriefContent(legacy, "format_only");
    expect(brief?.holdings).toEqual([]);
    expect(brief?.email_teaser).toBe("");
  });
});
