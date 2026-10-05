import { z } from "zod";
import type { PersonalizationMode } from "@/lib/flags";

// Tolerant reader for briefs.items (docs/CONTRACTS.md#brief). Rows are written by the research
// service; a malformed field degrades to a default instead of breaking the page.

const str = z.string().catch("");
const strArray = z.array(z.string()).catch([]);
const num = z.number().nullable().catch(null);

/** PRD FR42: fixed order and display names, everywhere (docs/CONTRACTS.md#four-sections). */
export const SECTION_KEYS = ["company", "sector", "macro", "commentary"] as const;
export type SectionKey = (typeof SECTION_KEYS)[number];
export const SECTION_TITLES: Record<SectionKey, string> = {
  company: "Company",
  sector: "Sector & industry",
  macro: "Macro & policy",
  commentary: "Market commentary",
};

/** Founder decision 2026-10-01: shown in place of commentary items while COMMENTARY_SECTION_ENABLED is false. */
export const COMMENTARY_COMING_SOON = "This part of the brief is coming soon.";

const sectionItemSchema = z.object({
  headline: str,
  summary: str,
  // Integer 1-5, or null on code-built (degraded) items: "Unable to determine accurate importance rating" (PRD D21, founder 2026-10-01).
  importance: z.number().int().min(1).max(5).nullable().catch(null),
  category: str,
  link_to_company: str,
  attribution: str,
  source_urls: strArray,
  // Story 4.12: copied from the digest by code; null (or absent in older briefs) renders no date.
  published_at: z.string().nullable().catch(null),
});

const fundamentalsSchema = z
  .object({
    pe_ratio: num,
    eps_ttm: num,
    revenue_ttm: num,
    market_cap: num,
    // PRD F27 (Story 3.11): each null when the data plan doesn't give it; shown as "not available".
    high_52w: num,
    low_52w: num,
    beta: num,
    dividend_yield_pct: num,
    net_margin_pct: num,
    revenue_growth_pct: num,
    eps_growth_pct: num,
    debt_to_equity: num,
    forward_pe: num,
    avg_volume_10d: num,
    currency: str,
    as_of: str,
    source: str,
    url: str,
  })
  .nullable()
  .catch(null);

// PRD F27: the latest price and its move (copied from the provider's quote by code).
const quoteSchema = z
  .object({ price: z.number(), prev_close: num, change_pct: z.number(), change: num, as_of: str })
  .nullable()
  .catch(null);

// PRD F27: price-history figures computed in code (null while TECHNICALS_ENABLED is off in research).
const technicalsSchema = z
  .object({ sma_50: num, sma_200: num, rsi_14: num, last_volume: num, volume_vs_10d: num, as_of: str, source: str })
  .nullable()
  .catch(null);

const holdingSchema = z.object({
  symbol: str,
  materiality: z.number().min(0).max(5).catch(0),
  coverage: z.enum(["full", "quiet", "limited", "unavailable"]).catch("full"),
  fundamentals: fundamentalsSchema,
  quote: quoteSchema,
  technicals: technicalsSchema,
  // All four keys (company, sector, macro, commentary); commentary is empty while the section is switched off.
  sections: z.record(z.string(), z.array(sectionItemSchema).catch([])).catch({}),
});

export type BriefSectionItem = z.infer<typeof sectionItemSchema>;
export type BriefHolding = z.infer<typeof holdingSchema>;
export type KeyFigures = NonNullable<z.infer<typeof fundamentalsSchema>>;

export const briefContentSchema = z.object({
  title: str,
  intro: str,
  market: z.object({ summary: str, source_urls: strArray }).nullable().catch(null),
  items: z
    .array(
      z.object({
        symbol: str,
        headline: str,
        body: str,
        relevance_to_goals: str,
        materiality: z.number().min(0).max(5).catch(0),
        source_urls: strArray,
        published_at: z.string().nullable().catch(null),
      }),
    )
    .catch([]),
  quiet_holdings: strArray,
  upcoming: z.array(z.object({ date: str, symbol: str, event: str })).catch([]),
  learning_note: z.object({ term: str, explanation: str }).nullable().catch(null),
  // PRD v0.5 (F8, F9). Absent on older briefs, which keep the earlier layout.
  email_teaser: str,
  holdings: z.array(holdingSchema).catch([]),
});

export type BriefContent = z.infer<typeof briefContentSchema>;

/**
 * Structured content, or null if `items` isn't a brief object (e.g. the column default `[]`).
 * format_only: items ordered by materiality desc, then symbol, and relevance_to_goals is blanked.
 * goal_aware: the composer's order (materiality × position weight) is kept.
 */
export function parseBriefContent(items: unknown, mode: PersonalizationMode): BriefContent | null {
  if (!items || typeof items !== "object" || Array.isArray(items)) return null;
  const parsed = briefContentSchema.safeParse(items);
  if (!parsed.success) return null;
  if (mode === "goal_aware") return parsed.data;
  return {
    ...parsed.data,
    items: parsed.data.items
      .map((item) => ({ ...item, relevance_to_goals: "" }))
      .sort((a, b) => b.materiality - a.materiality || a.symbol.localeCompare(b.symbol)),
  };
}

/** Spec §5.2 significance labels: 1–2 Minor, 3 Notable, 4–5 Significant; 0 has no badge. */
export function significanceLabel(materiality: number): "Minor" | "Notable" | "Significant" | null {
  const level = Math.round(materiality);
  if (level <= 0) return null;
  if (level <= 2) return "Minor";
  if (level === 3) return "Notable";
  return "Significant";
}

/** Only allow http(s) links from generated content. */
export function safeUrl(url: string): string | null {
  try {
    const u = new URL(url);
    return u.protocol === "https:" || u.protocol === "http:" ? u.toString() : null;
  } catch {
    return null;
  }
}

export function hostname(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

/** The holding's four sections in the fixed FR42 order; a missing key reads as an empty section. */
export function orderedSections(holding: BriefHolding): { key: SectionKey; title: string; items: BriefSectionItem[] }[] {
  return SECTION_KEYS.map((key) => ({
    key,
    title: SECTION_TITLES[key],
    items: holding.sections[key] ?? [],
  }));
}

/** FR43: a neutral text label. Never a colour, arrow, or icon. Null: the D21 wording (founder 2026-10-01). */
export function importanceLabel(importance: number | null): string {
  return importance === null ? "Unable to determine accurate importance rating" : `Importance ${importance}/5`;
}

export function hasNews(holding: BriefHolding): boolean {
  return (
    (holding.coverage === "full" || holding.coverage === "limited") &&
    Object.values(holding.sections).some((items) => items.length > 0)
  );
}

export function money(value: number): string {
  const abs = Math.abs(value);
  const [div, suffix] = abs >= 1e12 ? [1e12, "T"] : abs >= 1e9 ? [1e9, "B"] : abs >= 1e6 ? [1e6, "M"] : [1, ""];
  return `$${(value / div).toFixed(2)}${suffix}`;
}

/** The Company section's key figures (FR42): data with its as-of date and source, never model-written. */
export function keyFigures(
  figures: KeyFigures | null,
): { parts: { label: string; value: string }[]; meta: string } | null {
  if (!figures) return null;
  const parts: { label: string; value: string }[] = [];
  if (figures.pe_ratio !== null) parts.push({ label: "P/E", value: figures.pe_ratio.toFixed(1) });
  if (figures.eps_ttm !== null) parts.push({ label: "EPS (12 months)", value: money(figures.eps_ttm) });
  // Finnhub gives no revenue total; research derives it from market cap and P/S, or leaves it null (QA S5).
  parts.push({
    label: "Revenue (12 months)",
    value: figures.revenue_ttm !== null ? money(figures.revenue_ttm) : "not available",
  });
  if (figures.market_cap !== null) parts.push({ label: "Market cap", value: money(figures.market_cap) });
  if (parts.length === 1 && figures.revenue_ttm === null) return null; // nothing but "not available"
  const meta = [figures.as_of ? `as of ${figures.as_of}` : "", figures.source ? `source: ${figures.source}` : ""]
    .filter(Boolean)
    .join(", ");
  return { parts, meta };
}

const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/;

/**
 * Story 4.12: a short publication date ("Oct 2") for an item. Date-only values are shown as written; timestamps are
 * shown in US Eastern time (the market's calendar), so a story filed late on Oct 2 Eastern still reads "Oct 2".
 * Missing or unparseable values give null, and the page shows no date.
 */
export function publishedLabel(value: string | null): { text: string; dateTime: string } | null {
  if (!value) return null;
  const trimmed = value.trim();
  const dateOnly = DATE_ONLY.test(trimmed);
  // Timestamps without an offset are UTC (QA nit); date-only values are calendar dates, not instants.
  const hasOffset = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(trimmed);
  const date = dateOnly ? new Date(`${trimmed}T12:00:00Z`) : new Date(hasOffset ? trimmed : `${trimmed}Z`);
  if (Number.isNaN(date.getTime())) return null;
  const timeZone = dateOnly ? "UTC" : "America/New_York";
  const text = new Intl.DateTimeFormat("en-US", { timeZone, month: "short", day: "numeric" }).format(date);
  return { text, dateTime: dateOnly ? trimmed : date.toISOString() };
}
