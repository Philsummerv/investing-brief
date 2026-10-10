import type { BriefSectionItem, SectionKey } from "@/lib/brief";
import data from "@/lib/glossary-data.json";
import {
  FIGURE_GLOSSARY,
  buildTermMatcher,
  markTerms,
  type FigureId,
  type GlossaryEntry,
  type GlossaryLevel,
  type TermSegment,
} from "@/lib/glossary";

// Story 11.2: the curated glossary (generated from services/chat/chat/kb/glossary.md; do not edit the JSON by hand).
// Imported only by server components, so the full list never ships to the browser; each marked term passes its own
// entry to the popover.

export const GLOSSARY_VERSION: string = data.glossary_version;
export const GLOSSARY: readonly GlossaryEntry[] = data.terms as GlossaryEntry[];
export const GLOSSARY_BY_ID: ReadonlyMap<string, GlossaryEntry> = new Map(GLOSSARY.map((e) => [e.id, e]));
export const GLOSSARY_MATCHER = buildTermMatcher(GLOSSARY);

/** A stock-card figure's explanation at the reader's level (Story 11.2 AC6); the F27 line when no entry covers it. */
export function figureExplanation(id: FigureId, level: GlossaryLevel): string {
  return GLOSSARY.find((e) => e.figures.includes(id))?.text[level] ?? FIGURE_GLOSSARY[id];
}

/** One brief item's marked texts: its summary, and its "Link to the company:" line (macro items). */
export type ItemTerms = { summary: TermSegment[]; link: TermSegment[] };

/**
 * Marks one stock card's item texts in reading order (Story 11.2 AC3): the first use of each term on the card, at most
 * MAX_MARKED_TERMS. Headlines, attributions, dates and sources are never marked. `sections` are the sections the card
 * shows (commentary only when its section is on), each with its items in order.
 */
export function markCardTerms(
  sections: readonly { key: SectionKey; items: readonly BriefSectionItem[] }[],
): ItemTerms[][] {
  // The "Link to the company:" line only shows on macro items, so only those count.
  const texts = sections.flatMap((s) =>
    s.items.flatMap((item) => [item.summary, s.key === "macro" ? item.link_to_company : ""]),
  );
  const marked = markTerms(texts, GLOSSARY_MATCHER);
  let n = 0;
  return sections.map((s) => s.items.map(() => ({ summary: marked[n++], link: marked[n++] })));
}
