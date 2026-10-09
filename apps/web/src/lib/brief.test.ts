import { describe, expect, it } from "vitest";
import {
  COMMENTARY_COMING_SOON,
  hasNews,
  importanceLabel,
  keyFigures,
  orderedSections,
  parseBriefContent,
  shownThemes,
} from "@/lib/brief";
import { commentaryEnabled } from "@/lib/flags";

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
      // Keys arrive in any order; commentary is empty while the section is switched off.
      sections: {
        macro: [item("Fed holds rates", 2, { link_to_company: "It issues bonds." })],
        company: [item("Expands buyback", 3), item("Filed 8-K", null)],
        sector: [],
        commentary: [],
      },
    },
    { symbol: "MSFT", materiality: 0, coverage: "quiet", fundamentals: null, sections: { company: [], sector: [], macro: [] } },
  ],
};

describe("four-section briefs (PRD v0.5)", () => {
  it("parses holdings and keeps the fixed order of all four sections", () => {
    const brief = parseBriefContent(v05, "format_only");
    expect(brief?.email_teaser).toBe("Something new today for AAPL.");
    const [aapl, msft] = brief!.holdings;
    expect(orderedSections(aapl).map((s) => s.title)).toEqual([
      "Company",
      "Sector & industry",
      "Macro & policy",
      "Market commentary",
    ]);
    expect(orderedSections(msft).map((s) => s.key)).toEqual(["company", "sector", "macro", "commentary"]);
    expect(orderedSections(aapl)[1].items).toEqual([]); // rendered "Nothing new"
    expect(hasNews(aapl)).toBe(true);
    expect(hasNews(msft)).toBe(false);
  });

  it("keeps commentary items as the fourth section when the section is switched on", () => {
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

  it("formats the key figures with their as-of date and source", () => {
    const aapl = parseBriefContent(v05, "format_only")!.holdings[0];
    expect(keyFigures(aapl.fundamentals)).toEqual({
      parts: [
        { label: "P/E", value: "35.1" },
        { label: "EPS (12 months)", value: "$6.59" },
        { label: "Revenue (12 months)", value: "not available" },
        { label: "Market cap", value: "$3.42T" },
      ],
      meta: "as of 2026-09-16, source: finnhub",
    });
    expect(keyFigures(null)).toBeNull();
    const withRevenue = { ...aapl.fundamentals!, revenue_ttm: 390_857_000_000 };
    expect(keyFigures(withRevenue)!.parts).toContainEqual({ label: "Revenue (12 months)", value: "$390.86B" });
  });

  it("reads the commentary switch as off unless the env says true (founder decision 2026-10-01)", () => {
    const before = process.env.COMMENTARY_SECTION_ENABLED;
    delete process.env.COMMENTARY_SECTION_ENABLED;
    expect(commentaryEnabled()).toBe(false);
    process.env.COMMENTARY_SECTION_ENABLED = "true";
    expect(commentaryEnabled()).toBe(true);
    if (before === undefined) delete process.env.COMMENTARY_SECTION_ENABLED;
    else process.env.COMMENTARY_SECTION_ENABLED = before;
    expect(COMMENTARY_COMING_SOON).toBe("This part of the brief is coming soon.");
  });

  it("reads connect-the-dots themes, and none when the brief has none (Story 11.1)", () => {
    const theme = {
      text: "2 of your holdings (AAPL, NVDA) are linked to the same story today: Chip tariff review widens",
      symbols: ["AAPL", "NVDA"],
      refs: ["AAPL.sector.0", "NVDA.sector.0"],
      source_urls: ["https://www.reuters.com/x"],
    };
    const odd = { text: "", symbols: ["AAPL", "NVDA"], refs: [], source_urls: [] };
    const brief = parseBriefContent({ ...v05, themes: [theme, odd, { ...theme, symbols: ["AAPL"] }] }, "format_only");
    expect(shownThemes(brief!)).toEqual([theme]);
    expect(parseBriefContent(v05, "format_only")!.themes).toEqual([]);
    expect(parseBriefContent({ ...v05, themes: "bad" }, "format_only")!.themes).toEqual([]);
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
