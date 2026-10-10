// Plain-English explanations for the stock card's figures (PRD F27, Story 3.11). This is the first slice of Story 11.2
// "Learn as you read": static text, no AI at read time. Each line describes what a number is; none says what a value
// means for the stock or what to do (NFR1, FR20). Founder approves wording changes.
// While the Story 11.2 switches are off these lines are what readers see; with them on, the card uses the curated
// glossary's text for the reader's level instead (lib/glossary-data.ts). Remove them once GLOSSARY_ENABLED is on.

export const FIGURE_GLOSSARY = {
  price:
    "The latest price, and how much it changed from the previous trading day's closing price.",
  pe: "Price-to-earnings: the share price divided by the company's earnings per share over the last 12 months.",
  forward_pe:
    "The share price divided by analysts' estimate of earnings per share for the next 12 months.",
  eps: "Earnings per share: the company's profit over the last 12 months divided by its number of shares.",
  revenue:
    "The company's total sales over the last 12 months. Here it is worked out from market value and the price-to-sales ratio, so it is approximate.",
  market_cap: "Market value: the share price times the number of shares the company has issued.",
  range_52w:
    "The highest and lowest prices of the past 52 weeks, and where the latest price sits between them.",
  beta: "How much the stock's price has tended to move compared with the overall market. A value of 1 means about as much as the market.",
  dividend_yield:
    "The yearly dividend per share divided by the share price, as a percentage, based on the latest declared dividend.",
  net_margin: "The share of revenue left as profit after all costs, over the last 12 months.",
  revenue_growth:
    "How much revenue over the last 12 months changed compared with the 12 months before.",
  eps_growth:
    "How much earnings per share over the last 12 months changed compared with the 12 months before.",
  debt_to_equity: "Total debt divided by shareholders' equity, from the latest balance sheet.",
  avg_volume: "The average number of shares traded per day over the last 10 trading days.",
  volume_vs_avg: "The latest day's trading volume compared with the average of the 10 trading days before it.",
  sma_50: "The average closing price over the last 50 trading days.",
  sma_200: "The average closing price over the last 200 trading days.",
  rsi: "Measures how fast and how much the price has moved over the last 14 days, on a 0–100 scale.",
} as const;

export type FigureId = keyof typeof FIGURE_GLOSSARY;

/** Words that must never appear in the figures' explanations or labels (trading signals, advice). */
export const FORBIDDEN_FIGURE_WORDS = [
  "overbought",
  "oversold",
  "golden cross",
  "death cross",
  "bullish",
  "bearish",
  "buy",
  "sell",
  "should",
  "undervalued",
  "overvalued",
  "cheap",
  "expensive",
  "signal",
];

// ---------------------------------------------------------------------------------------------------------------------
// Story 11.2 "Learn as you read" (docs/CONTRACTS.md#glossary). The entries are curated in
// services/chat/chat/kb/glossary.md and copied to glossary-data.json by `python -m chat.kb.glossary --write`. Code, not
// the model, marks terms in the brief: the first use of each term per stock card, whole words only.

export const GLOSSARY_LEVELS = ["beginner", "intermediate", "advanced"] as const;
export type GlossaryLevel = (typeof GLOSSARY_LEVELS)[number];

export const GLOSSARY_LEVEL_LABELS: Record<GlossaryLevel, string> = {
  beginner: "Beginner",
  intermediate: "Intermediate",
  advanced: "Advanced",
};

export type GlossaryEntry = {
  id: string;
  term: string;
  aliases: string[];
  figures: string[];
  kb: string | null;
  sources: string[];
  /** What "Ask in chat" types into the chat box, for example "What does beta mean?". */
  ask: string;
  text: Record<GlossaryLevel, string>;
};

/**
 * QA M3: facts about how a stock-card figure is computed, kept under the glossary text when the switch is on (the
 * general definition alone would hide them). Same wording rules as FIGURE_GLOSSARY.
 */
export const FIGURE_NOTES: Partial<Record<FigureId, string>> = {
  revenue: "Here it is worked out from market value and the price-to-sales ratio, so it is approximate.",
  avg_volume: "Here: the average number of shares traded per day over the last 10 trading days.",
  volume_vs_avg:
    "Here: the latest day's volume divided by the average of the 10 trading days before it. 1.35x means 35% more shares traded than that average.",
};

/** Plain text, or a marked glossary term (`text` is the brief's own wording, `id` the entry). */
export type TermSegment = string | { text: string; id: string };

/** At most this many marked terms per stock card, so a dense paragraph stays readable. */
export const MAX_MARKED_TERMS = 8;

/** The questionnaire's experience level (FR6); a missing or unknown level uses the beginner text. */
export function glossaryLevel(questionnaire: unknown): GlossaryLevel {
  const value = (questionnaire as { experience?: unknown } | null)?.experience;
  return GLOSSARY_LEVELS.includes(value as GlossaryLevel) ? (value as GlossaryLevel) : "beginner";
}

/** The reader's "Define financial terms when they come up" answer (`chat_glossary`, default on). */
export function termExplanationsOn(questionnaire: unknown): boolean {
  return (questionnaire as { chat_glossary?: unknown } | null)?.chat_glossary !== false;
}

/** One level simpler (-1) or more detailed (+1), or null at either end. */
export function shiftLevel(level: GlossaryLevel, step: -1 | 1): GlossaryLevel | null {
  return GLOSSARY_LEVELS[GLOSSARY_LEVELS.indexOf(level) + step] ?? null;
}

type Alias = { alias: string; id: string; exact: boolean };
export type TermMatcher = { pattern: RegExp; byLower: Map<string, Alias[]> };

const escapeRegExp = (s: string) => s.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&");

/**
 * One case-insensitive pattern over every alias, longest first, so "dividend yield" wins over "dividend". A term is a
 * whole word: no letter, digit or hyphen on either side, so "GAAP" is not found inside "non-GAAP" and "10-K" not inside
 * "110-K". A trailing "s" or "es" is allowed ("ETFs", "10-Ks").
 */
export function buildTermMatcher(entries: readonly GlossaryEntry[]): TermMatcher {
  const aliases: Alias[] = entries.flatMap((e) => e.aliases.map((alias) => ({ alias, id: e.id, exact: /[A-Z]/.test(alias) })));
  aliases.sort((a, b) => b.alias.length - a.alias.length);
  const byLower = new Map<string, Alias[]>();
  for (const a of aliases) byLower.set(a.alias.toLowerCase(), [...(byLower.get(a.alias.toLowerCase()) ?? []), a]);
  const body = aliases.map((a) => escapeRegExp(a.alias)).join("|");
  return { pattern: new RegExp(`(?<![A-Za-z0-9-])(?:${body})(?:es|s)?(?![A-Za-z0-9-])`, "gi"), byLower };
}

/**
 * Case-aware: an alias with a capital letter matches only as written ("EPS", "Fed", "10-K"); an all-lowercase alias
 * matches as written or with a capital first letter, never in ALL CAPS, so "beta" never marks the ticker BETA.
 */
function resolve(match: string, matcher: TermMatcher): Alias | null {
  for (const core of [match, match.replace(/s$/, ""), match.replace(/es$/, "")]) {
    for (const a of matcher.byLower.get(core.toLowerCase()) ?? []) {
      const capitalized = a.alias.charAt(0).toUpperCase() + a.alias.slice(1);
      if (core === a.alias || (!a.exact && core === capitalized)) return a;
    }
  }
  return null;
}

const REGULATORS =
  "FDA|SEC|IRS|FAA|EPA|FTC|FCC|CMS|OSHA|FINRA|Treasury|agency|agencies|regulatory|regulators?|federal|government|official|state";

/**
 * QA M4 / L1: aliases that often mean something else in news text. A match is left plain when the words just before
 * it (`before`, tested against the text up to the match) or just after it (`after`, against the rest) say so.
 */
const CONTEXT_SKIPS: Record<string, { before?: RegExp; after?: RegExp }> = {
  beta: {
    before: /\b(?:open|closed|public|private|in)\s+$/i,
    after: /^[\s-]+(?:versions?|tests?|testing|testers?|programs?|releases?|launch(?:es)?|software|access|features?|users?)\b/i,
  },
  guidance: {
    before: new RegExp(`\\b(?:${REGULATORS})(?:'s|’s)?\\s+(?:(?:draft|final|new|updated|interim|proposed)\\s+)?$`, "i"),
  },
  yield: {
    before: /\b(?:could|would|may|might|will|to|can|did|does|not|should)\s+$/i,
    after: /^\s+(?:savings|results|benefits|improvements?|insights?|a|an|the)\b/i,
  },
  fed: { after: /^\s+up\b/i },
  sales: {
    before: /\b(?:insider|share|stock|unit|vehicle|car|home|existing-home|new-home|retail|asset)\s+$/i,
    after: /^\s+(?:tax|taxes|force|team|staff|reps?|representatives?|people|of\s+(?:shares|stock))\b/i,
  },
  volume: {
    before:
      /\b(?:unit|units|shipment|shipments|sales|order|orders|production|delivery|deliveries|transaction|transactions|call|freight|passenger|loan|mortgage|data|traffic|sound|search)\s+$/i,
    after: /^\s+of\s+(?:sales|shipments|orders|units|deliveries|loans|traffic|calls|transactions)\b/i,
  },
  acquisition: {
    before: /\b(?:customer|user|subscriber|talent|data|land|equipment|asset|property|spectrum)\s+$/i,
    after: /^\s+(?:costs?|channels?)\b/i,
  },
};
CONTEXT_SKIPS.yields = CONTEXT_SKIPS.yield;

const CORPORATE_SUFFIX =
  /[,\s]+(?:inc\.?|incorporated|corp\.?|corporation|co\.?|company|ltd\.?|limited|plc|llc|holdings?|group|n\.?v\.?|s\.?a\.?|ag|se|class\s+[a-z])$/i;

/** The company name as written and without its corporate suffixes ("Beta Technologies, Inc." → "Beta Technologies"). */
function nameVariants(name: string): string[] {
  const variants = [name.trim()];
  let short = name.trim();
  while (CORPORATE_SUFFIX.test(short)) {
    short = short.replace(CORPORATE_SUFFIX, "").trim();
    variants.push(short);
  }
  return [...new Set(variants)].filter((v) => v.length >= 3);
}

/** Character ranges where one of the card's company names appears; terms inside them are left plain. */
function nameRanges(text: string, names: readonly string[]): [number, number][] {
  const ranges: [number, number][] = [];
  const lower = text.toLowerCase();
  for (const variant of names.flatMap(nameVariants)) {
    const needle = variant.toLowerCase();
    for (let i = lower.indexOf(needle); i >= 0; i = lower.indexOf(needle, i + 1)) ranges.push([i, i + needle.length]);
  }
  return ranges;
}

/** Why a match is not a glossary use here: a company name, a context rule, or a capitalized name ("Beta Technologies"). */
function skipped(text: string, start: number, end: number, alias: Alias, names: [number, number][]): boolean {
  if (names.some(([a, b]) => start < b && end > a)) return true;
  const rule = CONTEXT_SKIPS[alias.alias.toLowerCase()];
  const before = text.slice(0, start);
  const after = text.slice(end);
  if (rule?.before?.test(before) || rule?.after?.test(after)) return true;
  // A lowercase alias written with a capital, followed by another capitalized word, is most likely part of a name.
  return !alias.exact && /^[A-Z]/.test(text.slice(start, end)) && /^\s+[A-Z][a-z]/.test(after);
}

export type MarkOptions = {
  /** At most this many marked terms in all (default MAX_MARKED_TERMS). */
  max?: number;
  /** The card's company name(s), from `securities.name`; a term inside one is left plain. */
  names?: readonly string[];
};

/**
 * Splits texts into plain and marked segments, marking only the first use of each term across all the texts (one
 * stock card's items, in reading order) and at most `max` terms in all. Texts without a term come back as one string.
 */
export function markTerms(texts: readonly string[], matcher: TermMatcher, options: MarkOptions = {}): TermSegment[][] {
  const { max = MAX_MARKED_TERMS, names = [] } = options;
  const seen = new Set<string>();
  return texts.map((text) => {
    const segments: TermSegment[] = [];
    const pattern = new RegExp(matcher.pattern.source, matcher.pattern.flags);
    const protectedRanges = nameRanges(text, names);
    let last = 0;
    for (let m = pattern.exec(text); m; m = pattern.exec(text)) {
      if (seen.size >= max) break;
      const alias = resolve(m[0], matcher);
      const end = m.index + m[0].length;
      if (!alias || seen.has(alias.id) || skipped(text, m.index, end, alias, protectedRanges)) continue;
      seen.add(alias.id);
      if (m.index > last) segments.push(text.slice(last, m.index));
      segments.push({ text: m[0], id: alias.id });
      last = end;
    }
    if (last < text.length || segments.length === 0) segments.push(text.slice(last));
    return segments;
  });
}

/** "Ask in chat": opens /chat with the entry's question typed in (not sent). */
export function askInChatHref(question: string): string {
  return `/chat?q=${encodeURIComponent(question)}`;
}


export const CHAT_PREFILL_MAX = 200;

/** The /chat?q= value, cleaned: first value only, no control characters, at most CHAT_PREFILL_MAX characters. */
export function chatPrefill(raw: string | string[] | undefined): string {
  const value = Array.isArray(raw) ? raw[0] : raw;
  // eslint-disable-next-line no-control-regex
  return (value ?? "").replace(/[\u0000-\u001f\u007f]/g, " ").trim().slice(0, CHAT_PREFILL_MAX);
}

/** "investor.gov" from a source URL, for the popover's source link. */
export function sourceLabel(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "Source";
  }
}
