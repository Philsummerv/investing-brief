import type { BriefHolding } from "@/lib/brief";
import { keyFigures } from "@/lib/brief";
import { formatShortDate, isIsoDate } from "@/lib/dates";
import { FIGURE_GLOSSARY, type FigureId } from "@/lib/glossary";

// The stock card's figures band (PRD F27, Story 3.11; front-end spec §14.3). Every value comes straight from the
// brief data, which research copies from the market-data provider; nothing here is model-written.

export type Figure = { id: FigureId; label: string; value: string; explanation: string };

export type PriceLine = { label: string; price: string; changePct: number; change: string | null };

export type Range52w = { low: string; high: string; position: number; spoken: string };

export type StockFigures = {
  price: PriceLine | null;
  main: Figure[];
  more: Figure[];
  range: Range52w | null;
  technicalsNote: string | null;
  meta: string;
};

export const TECHNICALS_UNAVAILABLE =
  "50-day and 200-day averages and RSI need daily price history, which our current data plan doesn't include.";

const NA = "not available";

function fig(id: FigureId, label: string, value: string): Figure {
  return { id, label, value, explanation: FIGURE_GLOSSARY[id] };
}

const pct = (v: number | null, signed = false) =>
  v === null ? NA : `${signed && v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(2)}%`;
const ratio = (v: number | null) => (v === null ? NA : v.toFixed(2));
const shares = (v: number) =>
  v >= 1e9 ? `${(v / 1e9).toFixed(2)}B` : v >= 1e6 ? `${(v / 1e6).toFixed(2)}M` : v >= 1e3 ? `${(v / 1e3).toFixed(1)}K` : `${v}`;
const dollars = (v: number) => `$${v.toFixed(2)}`;

const MAIN_IDS: Record<string, FigureId> = {
  "P/E": "pe",
  "EPS (12 months)": "eps",
  "Revenue (12 months)": "revenue",
  "Market cap": "market_cap",
};

export function stockFigures(holding: BriefHolding): StockFigures | null {
  const f = holding.fundamentals;
  const q = holding.quote;
  const t = holding.technicals;
  const base = keyFigures(f);
  const main = (base?.parts ?? []).map((p) => fig(MAIN_IDS[p.label] ?? "pe", p.label, p.value));

  const closeDay = q?.as_of?.slice(0, 10) ?? "";
  const price: PriceLine | null = q
    ? {
        // QA nit: say which close the price is from ("Price (close of Fri, Oct 2)").
        label: isIsoDate(closeDay) ? `Price (close of ${formatShortDate(closeDay)})` : "Price",
        price: dollars(q.price),
        changePct: q.change_pct,
        change: q.change === null ? null : `${q.change > 0 ? "+" : q.change < 0 ? "−" : ""}$${Math.abs(q.change).toFixed(2)}`,
      }
    : null;

  let range: Range52w | null = null;
  if (f && q && f.high_52w !== null && f.low_52w !== null && f.high_52w > f.low_52w) {
    const position = Math.min(1, Math.max(0, (q.price - f.low_52w) / (f.high_52w - f.low_52w)));
    range = {
      low: dollars(f.low_52w),
      high: dollars(f.high_52w),
      position,
      spoken: `Latest price ${dollars(q.price)} is ${Math.round(position * 100)} percent of the way from the 52-week low of ${dollars(f.low_52w)} to the 52-week high of ${dollars(f.high_52w)}.`,
    };
  }

  const more: Figure[] = [];
  if (f) {
    more.push(
      fig("range_52w", "52-week range", f.low_52w !== null && f.high_52w !== null ? `${dollars(f.low_52w)} – ${dollars(f.high_52w)}` : NA),
      fig("forward_pe", "Forward P/E", f.forward_pe === null ? NA : f.forward_pe.toFixed(1)),
      fig("beta", "Beta", ratio(f.beta)),
      fig("dividend_yield", "Dividend yield", pct(f.dividend_yield_pct)),
      fig("net_margin", "Net profit margin (12 months)", pct(f.net_margin_pct)),
      fig("revenue_growth", "Revenue growth (12 months, year on year)", pct(f.revenue_growth_pct, true)),
      fig("eps_growth", "EPS growth (12 months, year on year)", pct(f.eps_growth_pct, true)),
      fig("debt_to_equity", "Debt to equity", ratio(f.debt_to_equity)),
      fig("avg_volume", "Average volume (10 days)", f.avg_volume_10d === null ? NA : `${shares(f.avg_volume_10d)} shares`),
    );
  }
  if (t) {
    more.push(
      fig("volume_vs_avg", "Volume vs 10-day average", t.volume_vs_10d === null ? NA : `${t.volume_vs_10d.toFixed(2)}×`),
      fig("sma_50", "50-day average", t.sma_50 === null ? NA : dollars(t.sma_50)),
      fig("sma_200", "200-day average", t.sma_200 === null ? NA : dollars(t.sma_200)),
      fig("rsi", "RSI (14 days)", t.rsi_14 === null ? NA : t.rsi_14.toFixed(0)),
    );
  }
  // Briefs written before F27 have none of the extra fields: hide "More figures" entirely instead of a list of
  // "not available" (QA nit). With price-history figures present, the list always shows.
  const noExtras = !t && more.every((m) => m.value === NA);
  if (noExtras) more.length = 0;
  if (!price && main.length === 0 && more.length === 0) return null;
  const extraMeta = t?.as_of ? `price history as of ${t.as_of}` : "";
  return {
    price,
    main,
    more,
    range,
    technicalsNote: t || noExtras ? null : TECHNICALS_UNAVAILABLE,
    meta: [base?.meta ?? "", extraMeta].filter(Boolean).join("; "),
  };
}

