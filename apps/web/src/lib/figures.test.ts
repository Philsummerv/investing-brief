import { describe, expect, it } from "vitest";
import { parseBriefContent } from "@/lib/brief";
import { TECHNICALS_UNAVAILABLE, stockFigures } from "@/lib/figures";
import { FIGURE_GLOSSARY, FORBIDDEN_FIGURE_WORDS, type FigureId } from "@/lib/glossary";

const fundamentals = {
  pe_ratio: 35.1,
  eps_ttm: 6.59,
  revenue_ttm: 390_857_000_000,
  market_cap: 3.42e12,
  high_52w: 260.1,
  low_52w: 164.08,
  beta: 1.24,
  dividend_yield_pct: 0.44,
  net_margin_pct: 24.3,
  revenue_growth_pct: 2.02,
  eps_growth_pct: -1.5,
  debt_to_equity: 1.87,
  forward_pe: null,
  avg_volume_10d: 52_340_000,
  currency: "USD",
  as_of: "2026-10-03",
  source: "finnhub",
  url: "",
};
const quote = { price: 231.5, prev_close: 226.4, change_pct: 2.25, change: 5.1, as_of: "2026-10-02T20:00:00+00:00" };

function holding(extra: Record<string, unknown> = {}) {
  const brief = parseBriefContent(
    {
      title: "t", intro: "", market: null, items: [], quiet_holdings: [], upcoming: [], learning_note: null,
      sms_text: "", email_teaser: "",
      holdings: [{ symbol: "AAPL", materiality: 3, coverage: "full", fundamentals, quote, technicals: null,
                   sections: { company: [], sector: [], macro: [], commentary: [] }, ...extra }],
    },
    "format_only",
  );
  return brief!.holdings[0];
}

describe("stock card figures (PRD F27)", () => {
  it("shows the price move, the main figures, and the extra figures from data", () => {
    const f = stockFigures(holding())!;
    expect(f.price).toEqual({ label: "Price (close of Fri, Oct 2)", price: "$231.50", changePct: 2.25, change: "+$5.10" });
    expect(f.main.map((m) => [m.label, m.value])).toEqual([
      ["P/E", "35.1"],
      ["EPS (12 months)", "$6.59"],
      ["Revenue (12 months)", "$390.86B"],
      ["Market cap", "$3.42T"],
    ]);
    const more = Object.fromEntries(f.more.map((m) => [m.id, m.value]));
    expect(more).toEqual({
      range_52w: "$164.08 – $260.10",
      forward_pe: "not available",
      beta: "1.24",
      dividend_yield: "0.44%",
      net_margin: "24.30%",
      revenue_growth: "+2.02%",
      eps_growth: "−1.50%",
      debt_to_equity: "1.87",
      avg_volume: "52.34M shares",
    });
    expect(f.technicalsNote).toBe(TECHNICALS_UNAVAILABLE);
  });

  it("places the price in its 52-week range without judging it", () => {
    const range = stockFigures(holding())!.range!;
    expect(range.position).toBeCloseTo((231.5 - 164.08) / (260.1 - 164.08), 5);
    expect(range.spoken).toBe(
      "Latest price $231.50 is 70 percent of the way from the 52-week low of $164.08 to the 52-week high of $260.10.",
    );
  });

  it("shows the price-history figures when research provides them", () => {
    const technicals = { sma_50: 221.4, sma_200: 205.9, rsi_14: 63.2, last_volume: 70e6, volume_vs_10d: 1.34, as_of: "2026-10-02", source: "finnhub" };
    const f = stockFigures(holding({ technicals }))!;
    const more = Object.fromEntries(f.more.map((m) => [m.id, `${m.label}: ${m.value}`]));
    expect(more.sma_50).toBe("50-day average: $221.40");
    expect(more.sma_200).toBe("200-day average: $205.90");
    expect(more.rsi).toBe("RSI (14 days): 63");
    expect(more.volume_vs_avg).toBe("Volume vs 10-day average: 1.34×");
    expect(f.technicalsNote).toBeNull();
    expect(f.meta).toContain("price history as of 2026-10-02");
  });

  it("hides More figures for briefs written before the extra fields existed", () => {
    const old = { pe_ratio: 35.1, eps_ttm: 6.59, revenue_ttm: null, market_cap: 3.42e12, currency: "USD", as_of: "2026-09-16", source: "finnhub", url: "" };
    const f = stockFigures(holding({ fundamentals: old, quote: { ...quote, as_of: "" } }))!;
    expect(f.more).toEqual([]);
    expect(f.technicalsNote).toBeNull();
    expect(f.price?.label).toBe("Price");
    expect(f.main.map((m) => m.label)).toEqual(["P/E", "EPS (12 months)", "Revenue (12 months)", "Market cap"]);
  });

  it("handles a flat move, a missing quote, and missing figures", () => {
    const flat = stockFigures(holding({ quote: { ...quote, change_pct: 0, change: 0 } }))!;
    expect(flat.price?.change).toBe("$0.00");
    const noQuote = stockFigures(holding({ quote: null }))!;
    expect(noQuote.price).toBeNull();
    expect(noQuote.range).toBeNull();
    expect(stockFigures(holding({ quote: null, fundamentals: null }))).toBeNull();
  });

  it("explains every figure plainly, never as a signal or advice", () => {
    const f = stockFigures(holding({ technicals: { sma_50: 1, sma_200: 1, rsi_14: 50, last_volume: 1, volume_vs_10d: 1, as_of: "", source: "" } }))!;
    for (const m of [...f.main, ...f.more]) expect(m.explanation).toBe(FIGURE_GLOSSARY[m.id as FigureId]);
    for (const [id, text] of Object.entries(FIGURE_GLOSSARY)) {
      expect(text.length, id).toBeGreaterThan(20);
      for (const word of FORBIDDEN_FIGURE_WORDS) {
        expect(new RegExp(`\\b${word}\\b`, "i").test(text), `${id} uses "${word}"`).toBe(false);
      }
    }
    expect(FIGURE_GLOSSARY.rsi).toBe(
      "Measures how fast and how much the price has moved over the last 14 days, on a 0–100 scale.",
    );
  });
});
