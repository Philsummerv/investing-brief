import { z } from "zod";
import type { PersonalizationMode } from "@/lib/flags";

// Tolerant reader for briefs.items (docs/CONTRACTS.md#brief). Rows are written by the research
// service; a malformed field degrades to a default instead of breaking the page.

const str = z.string().catch("");
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Story 8.2: the full change summary for one new 10-K or 10-Q. Null unless `id` is a UUID. */
export function filingChangePath(id: string | null | undefined): string | null {
  return id && UUID.test(id) ? `/briefs/filings/${id.toLowerCase()}` : null;
}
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

// Story 4.13: when the company says the event happened or was announced ("2026-09-24", "2026-09", or "2026-Q3"),
// checked and normalized by research and copied by code. Null (or absent in older briefs) falls back to published_at.
const eventDateSchema = z
  .object({
    value: z.string(),
    precision: z.enum(["day", "month", "quarter"]),
    kind: z.enum(["announced", "occurred", "reported", "scheduled"]),
  })
  .nullable()
  .catch(null);

export type EventDate = NonNullable<z.infer<typeof eventDateSchema>>;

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
  event_date: eventDateSchema,
  // Story 8.2: set by research on a "what changed in this filing" item; the item links to filingChangePath(id).
  filing_change_id: z.string().regex(UUID).nullable().catch(null),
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

// Story 11.1 (docs/CONTRACTS.md#themes): connect-the-dots lines built by research code from a fixed template, only for
// readers the THEMES_* switches allow. Absent on every other brief.
const themeSchema = z.object({ text: str, symbols: strArray, refs: strArray, source_urls: strArray });

export type BriefSectionItem = z.infer<typeof sectionItemSchema>;
export type BriefTheme = z.infer<typeof themeSchema>;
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
        event_date: eventDateSchema,
      }),
    )
    .catch([]),
  quiet_holdings: strArray,
  upcoming: z.array(z.object({ date: str, symbol: str, event: str })).catch([]),
  learning_note: z.object({ term: str, explanation: str }).nullable().catch(null),
  // PRD v0.5 (F8, F9). Absent on older briefs, which keep the earlier layout.
  email_teaser: str,
  holdings: z.array(holdingSchema).catch([]),
  themes: z.array(themeSchema).catch([]),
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

/** Story 11.1: the theme lines to show (at most 2, each naming 2 or more holdings); none when the brief has none. */
export function shownThemes(brief: BriefContent): BriefTheme[] {
  return brief.themes.filter((t) => t.text.trim() && t.symbols.length >= 2).slice(0, 2);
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
  const parts = publishedParts(value);
  return parts ? { text: parts.text, dateTime: parts.dateTime } : null;
}

/** publishedLabel plus the calendar day it falls on (YYYY-MM-DD, Eastern for timestamps). */
function publishedParts(value: string | null): { text: string; dateTime: string; day: string } | null {
  if (!value) return null;
  const trimmed = value.trim();
  const dateOnly = DATE_ONLY.test(trimmed);
  // Timestamps without an offset are UTC (QA nit); date-only values are calendar dates, not instants.
  const hasOffset = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(trimmed);
  const date = dateOnly ? new Date(`${trimmed}T12:00:00Z`) : new Date(hasOffset ? trimmed : `${trimmed}Z`);
  if (Number.isNaN(date.getTime())) return null;
  const timeZone = dateOnly ? "UTC" : "America/New_York";
  const text = new Intl.DateTimeFormat("en-US", { timeZone, month: "short", day: "numeric" }).format(date);
  const day = new Intl.DateTimeFormat("en-CA", { timeZone, year: "numeric", month: "2-digit", day: "2-digit" }).format(
    date,
  );
  return { text, dateTime: dateOnly ? trimmed : date.toISOString(), day };
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const EVENT_VERB: Record<EventDate["kind"], string> = {
  announced: "Announced",
  occurred: "Happened",
  reported: "Reported",
  scheduled: "Scheduled",
};
/** Story 4.13: an event that ended more than this many days before the brief's date gets an "(older news)" hint. */
export const OLDER_NEWS_DAYS = 7;

const pad = (n: number) => String(n).padStart(2, "0");
const dayNumber = (iso: string) => Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)) / 86_400_000;

/** First and last day (YYYY-MM-DD) an event date covers, its label, and a `<time dateTime>` value (null for a
 * quarter, which has no HTML form). Null if the value doesn't match its precision. */
function eventParts(
  event: EventDate,
  asOfYear: number | null,
): { start: string; end: string; text: string; dateTime: string | null } | null {
  const verb = EVENT_VERB[event.kind];
  const dayMatch = event.precision === "day" ? event.value.match(/^(\d{4})-(\d{2})-(\d{2})$/) : null;
  if (dayMatch) {
    const [y, mo, d] = [+dayMatch[1], +dayMatch[2], +dayMatch[3]];
    const date = new Date(Date.UTC(y, mo - 1, d));
    if (date.getUTCMonth() !== mo - 1 || date.getUTCDate() !== d) return null;
    const year = asOfYear !== null && y !== asOfYear ? `, ${y}` : "";
    const text = `${verb} ${MONTHS[mo - 1]} ${d}${year}`;
    return { start: event.value, end: event.value, text, dateTime: event.value };
  }
  const monthMatch = event.precision === "month" ? event.value.match(/^(\d{4})-(\d{2})$/) : null;
  if (monthMatch) {
    const [y, mo] = [+monthMatch[1], +monthMatch[2]];
    if (mo < 1 || mo > 12) return null;
    const last = new Date(Date.UTC(y, mo, 0)).getUTCDate();
    return {
      start: `${y}-${pad(mo)}-01`,
      end: `${y}-${pad(mo)}-${pad(last)}`,
      text: `${verb} ${MONTHS[mo - 1]} ${y}`,
      dateTime: event.value,
    };
  }
  const quarterMatch = event.precision === "quarter" ? event.value.match(/^(\d{4})-Q([1-4])$/) : null;
  if (quarterMatch) {
    const [y, q] = [+quarterMatch[1], +quarterMatch[2]];
    const last = new Date(Date.UTC(y, 3 * q, 0)).getUTCDate();
    // "Q3 2026 results" reads better than "Reported Q3 2026" for a quarter's results.
    const text = event.kind === "reported" ? `Q${q} ${y} results` : `${verb} Q${q} ${y}`;
    return { start: `${y}-${pad(3 * q - 2)}-01`, end: `${y}-${pad(3 * q)}-${pad(last)}`, text, dateTime: null };
  }
  return null;
}

export type ItemDateLabel = {
  /** The event date ("Announced Sep 24") or, without one, the publication date ("Oct 2"). */
  primary: { text: string; dateTime: string | null; srPrefix: string };
  /** The publication date when it differs from the event date ("Published Oct 2"). */
  secondary: { text: string; dateTime: string } | null;
  /** The event (or publication) ended more than OLDER_NEWS_DAYS before `asOf`. Never for scheduled events. */
  older: boolean;
};

/**
 * Story 4.13: the date line for one news item, with as much detail as we have: the event date (day, month, or
 * quarter), else the publication date (Story 4.12), else nothing. `asOf` is the brief's date (YYYY-MM-DD); it decides
 * the "(older news)" hint and whether a day needs its year.
 */
export function itemDateLabel(
  item: { event_date?: EventDate | null; published_at?: string | null },
  asOf?: string | null,
): ItemDateLabel | null {
  const today = asOf && /^\d{4}-\d{2}-\d{2}$/.test(asOf) ? asOf : null;
  const published = publishedParts(item.published_at ?? null);
  const olderThan = (end: string) => today !== null && dayNumber(today) - dayNumber(end) > OLDER_NEWS_DAYS;
  const event = item.event_date ? eventParts(item.event_date, today ? +today.slice(0, 4) : null) : null;
  if (event && item.event_date) {
    const outside = published !== null && (published.day < event.start || published.day > event.end);
    return {
      primary: { text: event.text, dateTime: event.dateTime, srPrefix: "" },
      secondary: published && outside ? { text: `Published ${published.text}`, dateTime: published.dateTime } : null,
      older: item.event_date.kind !== "scheduled" && olderThan(event.end),
    };
  }
  if (published) {
    return {
      primary: { text: published.text, dateTime: published.dateTime, srPrefix: "Published " },
      secondary: null,
      older: olderThan(published.day),
    };
  }
  return null;
}
