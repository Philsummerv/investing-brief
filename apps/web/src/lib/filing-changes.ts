import { z } from "zod";
import { safeUrl } from "@/lib/brief";

// Tolerant reader for filing_changes.summary (Story 8.2, docs/CONTRACTS.md#filing-changes). Rows are written by the
// research service; a malformed field degrades to a default instead of breaking the page.

const str = z.string().catch("");

/** The sections compared, in this order, with their plain names. */
export const FILING_SECTIONS = ["risk_factors", "legal_proceedings", "mdna"] as const;
export type FilingSectionKey = (typeof FILING_SECTIONS)[number];
export const FILING_SECTION_TITLES: Record<FilingSectionKey, string> = {
  risk_factors: "Risk Factors",
  legal_proceedings: "Legal Proceedings",
  mdna: "Management's Discussion and Analysis (MD&A)",
};

/** Neutral verbs: what the company did to its text, never whether that is good or bad. */
export const CHANGE_KIND_LABELS = { added: "Added", removed: "Removed", changed: "Reworded" } as const;
export type ChangeKind = keyof typeof CHANGE_KIND_LABELS;

const filingRefSchema = z.object({
  form: str,
  accession: str,
  filed_at: str,
  report_date: str,
  url: str,
});

const changeSchema = z.object({
  section: z.enum(FILING_SECTIONS),
  kind: z.enum(["added", "removed", "changed"]),
  summary: str,
  cites: z
    .array(z.object({ filing: z.enum(["new", "prior"]), section_title: str, url: str }))
    .catch([]),
});

const summarySchema = z.object({
  symbol: str,
  form: str,
  filing: filingRefSchema,
  prior: filingRefSchema,
  headline: str,
  overview: str,
  importance: z.number().int().min(1).max(5).nullable().catch(null),
  // A change that doesn't parse is left out rather than failing the page.
  changes: z
    .array(z.unknown())
    .catch([])
    .transform((items) => items.flatMap((c) => changeSchema.safeParse(c).data ?? [])),
  sections_compared: z.array(z.enum(FILING_SECTIONS).catch("risk_factors")).catch([]),
  // QA S4: found in both filings but left out because the layout changed too much (absent on older rows).
  sections_restructured: z.array(z.enum(FILING_SECTIONS).catch("risk_factors")).catch([]),
  figures_only_updates: z.number().int().min(0).catch(0),
  truncated: z.boolean().catch(false),
});

export type FilingChangeSummary = z.infer<typeof summarySchema>;
export type FilingChange = FilingChangeSummary["changes"][number];

/** The stored summary, or null if it isn't one (the page then says the summary isn't available). */
export function parseFilingChangeSummary(value: unknown): FilingChangeSummary | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const parsed = summarySchema.safeParse(value);
  if (!parsed.success || !parsed.data.symbol || !safeUrl(parsed.data.filing.url) || !safeUrl(parsed.data.prior.url)) {
    return null;
  }
  return parsed.data;
}

/** The changes grouped by section, in the fixed order; sections with no change are left out. */
export function changesBySection(
  summary: FilingChangeSummary,
): { key: FilingSectionKey; title: string; changes: FilingChange[] }[] {
  return FILING_SECTIONS.map((key) => ({
    key,
    title: FILING_SECTION_TITLES[key],
    changes: summary.changes.filter((c) => c.section === key),
  })).filter((group) => group.changes.length > 0);
}

/** "the 10-Q filed Aug 1, 2025" for a filing, from its YYYY-MM-DD date (shown as written, no time zone shift). */
export function filingLabel(ref: { form: string; filed_at: string }): string {
  const match = ref.filed_at.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!match) return `the ${ref.form}`;
  const date = new Date(Date.UTC(+match[1], +match[2] - 1, +match[3]));
  const text = new Intl.DateTimeFormat("en-US", { timeZone: "UTC", month: "short", day: "numeric", year: "numeric" }).format(
    date,
  );
  return `the ${ref.form} filed ${text}`;
}
