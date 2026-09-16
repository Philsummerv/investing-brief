import { z } from "zod";
import type { PersonalizationMode } from "@/lib/flags";

// Tolerant reader for briefs.items (docs/CONTRACTS.md#brief). Rows are written by the research
// service; a malformed field degrades to a default instead of breaking the page.

const str = z.string().catch("");
const strArray = z.array(z.string()).catch([]);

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
      }),
    )
    .catch([]),
  quiet_holdings: strArray,
  upcoming: z.array(z.object({ date: str, symbol: str, event: str })).catch([]),
  learning_note: z.object({ term: str, explanation: str }).nullable().catch(null),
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
