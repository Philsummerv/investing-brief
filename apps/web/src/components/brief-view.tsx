import type { BriefContent, BriefHolding, BriefSectionItem, SectionKey } from "@/lib/brief";
import Link from "next/link";
import {
  COMMENTARY_COMING_SOON,
  SECTION_TITLES,
  filingChangePath,
  hasNews,
  importanceLabel,
  orderedSections,
  shownThemes,
  significanceLabel,
} from "@/lib/brief";
import { formatShortDate, isIsoDate } from "@/lib/dates";
import { type Figure, type StockFigures, stockFigures } from "@/lib/figures";
import { FIGURE_GLOSSARY, type FigureId, type GlossaryLevel, type TermSegment } from "@/lib/glossary";
import { GLOSSARY_BY_ID, type ItemTerms, figureExplanation, markCardTerms } from "@/lib/glossary-data";
import { GlossaryTerm } from "@/components/glossary-term";
import { ItemDate, SourceLinks } from "@/components/source-links";
import { ImportancePill, PriceChange, cn } from "@/components/ui";

/**
 * Story 11.2: set only for readers the glossary switches allow who keep term explanations on. `names`: company names by
 * symbol (securities.name), so a term inside a card's own company name is left plain (QA M4).
 */
export type BriefGlossary = { level: GlossaryLevel; names?: Record<string, string> };

type Explain = (id: FigureId) => string;

/** Text with its marked terms as explanation buttons (Story 11.2). Unknown ids stay plain text. */
function TermText({ segments, level }: { segments: TermSegment[]; level: GlossaryLevel }) {
  return segments.map((s, i) => {
    if (typeof s === "string") return s;
    const entry = GLOSSARY_BY_ID.get(s.id);
    return entry ? <GlossaryTerm key={i} text={s.text} entry={entry} level={level} /> : s.text;
  });
}

/**
 * One figure with its plain-English explanation (PRD F27; first slice of Story 11.2 "Learn as you read"). A native
 * disclosure: opens by tap, click, Enter or Space, is announced by screen readers as expandable, and needs no
 * JavaScript. Never hover-only.
 */
function FigureItem({ figure, explain }: { figure: Figure; explain?: Explain }) {
  return (
    <li className="min-w-0">
      <details className="group">
        <summary className="flex min-h-[44px] cursor-pointer list-none flex-wrap items-center gap-x-2 rounded-md py-0.5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent sm:min-h-0 sm:items-baseline [&::-webkit-details-marker]:hidden">
          <span className="text-fg-3 underline decoration-line-dot decoration-dotted underline-offset-4">{figure.label}</span>
          <span className="font-mono tabular-nums text-fg">{figure.value}</span>
          <span className="sr-only">, show what this means</span>
        </summary>
        <p className="mt-1 max-w-prose text-[13px] leading-relaxed text-fg-3">
          {explain ? explain(figure.id) : figure.explanation}
        </p>
      </details>
    </li>
  );
}

/** Where the latest price sits in its 52-week range: a neutral track and marker, no colour judgement (spec §14). */
function RangeBar({ range }: { range: NonNullable<StockFigures["range"]> }) {
  return (
    <div className="flex items-center gap-2.5 text-[12px] text-fg-4" role="img" aria-label={range.spoken}>
      <span className="font-mono tabular-nums" aria-hidden>
        {range.low}
      </span>
      <span aria-hidden className="relative h-1.5 w-28 rounded-full bg-line-2 sm:w-36">
        <span
          className="absolute top-1/2 h-3 w-1.5 -translate-x-1/2 -translate-y-1/2 rounded-sm bg-fg-3"
          style={{ left: `${(range.position * 100).toFixed(1)}%` }}
        />
      </span>
      <span className="font-mono tabular-nums" aria-hidden>
        {range.high}
      </span>
    </div>
  );
}

/**
 * The stock card's figures band (spec §14.3): mono values, grey labels, green/red only for the price move. The main
 * figures always show; the rest sit behind a "More figures" disclosure so the band stays readable on phones.
 */
function FiguresBand({ figures, explain }: { figures: StockFigures; explain?: Explain }) {
  return (
    <div className="border-b border-line bg-sunken px-5 py-3.5 text-[13px] sm:px-6">
      <h4 className="sr-only">Key figures</h4>
      <div className="flex flex-wrap items-center gap-x-7 gap-y-2.5">
        {figures.price ? (
          <details className="group">
            <summary className="flex min-h-[44px] cursor-pointer list-none flex-wrap items-center gap-x-2 rounded-md py-0.5 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent sm:min-h-0 sm:items-baseline [&::-webkit-details-marker]:hidden">
              <span className="text-fg-3 underline decoration-line-dot decoration-dotted underline-offset-4">
                {figures.price.label}
              </span>
              <span className="font-mono text-[15px] font-semibold tabular-nums text-fg">{figures.price.price}</span>
              <PriceChange percent={figures.price.changePct} />
              {figures.price.change ? (
                <span className="font-mono tabular-nums text-fg-3">({figures.price.change})</span>
              ) : null}
              <span className="sr-only">, show what this means</span>
            </summary>
            <p className="mt-1 max-w-prose text-[13px] leading-relaxed text-fg-3">
              {explain ? explain("price") : FIGURE_GLOSSARY.price}
            </p>
          </details>
        ) : null}
        {figures.range ? <RangeBar range={figures.range} /> : null}
      </div>
      {figures.main.length > 0 ? (
        <ul className="mt-2.5 flex flex-wrap gap-x-7 gap-y-2">
          {figures.main.map((f) => (
            <FigureItem key={f.id} figure={f} explain={explain} />
          ))}
        </ul>
      ) : null}
      {figures.more.length > 0 || figures.technicalsNote ? (
        <details className="mt-2.5">
          <summary className="inline-flex min-h-[44px] cursor-pointer items-center rounded-md text-link focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent sm:min-h-0">
            More figures
          </summary>
          <ul className="mt-2 grid gap-x-7 gap-y-2 sm:grid-cols-2" aria-label="More figures">
            {figures.more.map((f) => (
              <FigureItem key={f.id} figure={f} explain={explain} />
            ))}
          </ul>
          {figures.technicalsNote ? <p className="mt-2 text-fg-4">{figures.technicalsNote}</p> : null}
        </details>
      ) : null}
      {figures.meta ? <p className="mt-2 text-[12px] text-fg-4">({figures.meta})</p> : null}
    </div>
  );
}

// Separation hierarchy (spec §14.4): stocks are separate cards (strongest), the four categories get a
// coloured 2px rule + square, and items inside a category get a dotted line.

/**
 * Significance badge (spec §5.2): five neutral squares + a text label, one hue at every level.
 * No red/green/amber, no "Major"/"Critical". Level 0 gets no badge.
 */
function SignificanceBadge({ value }: { value: number }) {
  const level = Math.max(0, Math.min(5, Math.round(value)));
  const label = significanceLabel(level);
  if (!label) return null;
  return (
    <span className="inline-flex items-center gap-2 text-xs text-fg-2">
      <span aria-hidden className="inline-flex gap-0.5">
        {[1, 2, 3, 4, 5].map((i) => (
          <span key={i} className={cn("h-2 w-2 rounded-[1px] border border-fg-3", i <= level && "bg-fg-3")} />
        ))}
      </span>
      <span className="sr-only">
        Significance: {label}, {level} of 5
      </span>
      <span aria-hidden>{label}</span>
    </span>
  );
}

const LIMITED_NOTE =
  "Limited coverage today: this is a short summary of the facts we collected (price change, filings, scheduled events), without our usual explanation.";

/** Category colours: the rule and square use the colour; muted commentary keeps a grey label for contrast. */
const SECTION_STYLE: Record<SectionKey, { rule: string; square: string; label: string }> = {
  company: { rule: "border-t-cat-company", square: "bg-cat-company", label: "text-cat-company" },
  sector: { rule: "border-t-cat-sector", square: "bg-cat-sector", label: "text-cat-sector" },
  macro: { rule: "border-t-cat-macro", square: "bg-cat-macro", label: "text-cat-macro" },
  commentary: { rule: "border-t-cat-commentary", square: "bg-cat-commentary", label: "text-fg-3" },
};

const emptyNote = "text-[15px] text-fg-4";

function SectionItemView({
  item,
  section,
  asOf,
  terms,
  level,
}: {
  item: BriefSectionItem;
  section: SectionKey;
  asOf?: string;
  terms?: ItemTerms;
  level?: GlossaryLevel;
}) {
  const changesPath = filingChangePath(item.filing_change_id);
  return (
    <li className="flex flex-col gap-1.5 border-t border-dotted border-line-dot pt-4 first:border-t-0 first:pt-0">
      <p className="text-base font-semibold text-fg">{item.headline}</p>
      {item.summary ? (
        <p className="leading-relaxed text-fg-2">
          {section === "commentary" && item.attribution ? (
            <span className="font-medium text-fg">According to {item.attribution}: </span>
          ) : null}
          {terms && level ? <TermText segments={terms.summary} level={level} /> : item.summary}
        </p>
      ) : null}
      {section === "macro" && item.link_to_company ? (
        <p className="text-fg-2">
          <span className="text-fg-3">Link to the company: </span>
          {terms && level ? <TermText segments={terms.link} level={level} /> : item.link_to_company}
        </p>
      ) : null}
      <div className="mt-0.5 flex flex-wrap items-center gap-x-3.5 gap-y-2">
        {/* FR43: one neutral style for every value; no colour, arrows, or icons. */}
        <ImportancePill label={importanceLabel(item.importance)} />
        <ItemDate eventDate={item.event_date} publishedAt={item.published_at} asOf={asOf} />
        <SourceLinks urls={item.source_urls} />
      </div>
      {/* Story 8.2: the full, cited change summary; the sources above are the new and the earlier filing. */}
      {changesPath ? (
        <Link href={changesPath} className="inline-flex min-h-11 items-center text-sm text-link hover:text-link-hover hover:underline sm:min-h-0">
          See what changed, section by section →
        </Link>
      ) : null}
    </li>
  );
}

/** One holding, its four sections in the fixed order (FR42). Headings in order for screen readers (NFR23). */
function HoldingView({
  holding,
  commentaryEnabled,
  asOf,
  glossary,
}: {
  holding: BriefHolding;
  commentaryEnabled: boolean;
  asOf?: string;
  glossary?: BriefGlossary | null;
}) {
  const id = `holding-${holding.symbol}`;
  const figures = stockFigures(holding);
  const sections = orderedSections(holding);
  // Story 11.2: the card's marked terms, in reading order; commentary counts only when its section is shown.
  const terms = glossary
    ? markCardTerms(
        sections.map((s) => (s.key === "commentary" && !commentaryEnabled ? { ...s, items: [] } : s)),
        glossary.names?.[holding.symbol] ? [glossary.names[holding.symbol]] : [],
      )
    : null;
  const level = glossary?.level;
  const explain: Explain | undefined = level ? (figureId) => figureExplanation(figureId, level) : undefined;
  return (
    <li
      className="overflow-hidden rounded-[18px] border border-t-[6px] border-line-3 border-t-accent bg-card shadow-card"
      aria-labelledby={id}
    >
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3 border-b border-line-2 bg-raised px-5 py-5 sm:px-6">
        <div className="flex min-w-0 items-center gap-3.5">
          <span
            aria-hidden
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-line-2 bg-hover font-mono text-[13px] font-semibold text-pill-fg"
          >
            {holding.symbol.slice(0, 2)}
          </span>
          <h3 id={id} className="font-mono text-[22px] font-bold tracking-[-0.01em] text-fg">
            {holding.symbol}
          </h3>
        </div>
        {holding.coverage === "limited" ? <p className="basis-full text-sm text-fg-3">{LIMITED_NOTE}</p> : null}
      </div>

      {figures ? <FiguresBand figures={figures} explain={explain} /> : null}

      <div className="flex flex-col gap-[22px] px-5 pb-6 pt-2.5 sm:px-6">
        {sections.map(({ key, title, items }, s) => {
          const style = SECTION_STYLE[key];
          return (
            <section key={key} aria-labelledby={`${id}-${key}`} className={cn("border-t-2 pt-3.5", style.rule)}>
              <h4
                id={`${id}-${key}`}
                className={cn("mb-3.5 flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.08em]", style.label)}
              >
                <span aria-hidden className={cn("h-2 w-2 rounded-[2px]", style.square)} />
                {title}
              </h4>
              {key === "commentary" && !commentaryEnabled ? (
                <p className={cn(emptyNote, "italic")}>{COMMENTARY_COMING_SOON}</p>
              ) : items.length === 0 ? (
                <p className={emptyNote}>Nothing new</p>
              ) : (
                <ul className="flex flex-col gap-4">
                  {items.map((item, i) => (
                    <SectionItemView
                      key={`${key}-${i}`}
                      item={item}
                      section={key}
                      asOf={asOf}
                      terms={terms?.[s][i]}
                      level={level}
                    />
                  ))}
                </ul>
              )}
            </section>
          );
        })}
      </div>
    </li>
  );
}

const sectionHeading = "mb-4 text-lg font-semibold text-fg";

/** PRD v0.5 layout (FR27, Story 4.11): holdings with news, then quiet holdings compactly, then unavailable ones. */
function FourSectionHoldings({
  holdings,
  commentaryEnabled,
  asOf,
  glossary,
}: {
  holdings: BriefHolding[];
  commentaryEnabled: boolean;
  asOf?: string;
  glossary?: BriefGlossary | null;
}) {
  const withNews = holdings.filter(hasNews);
  const quiet = holdings.filter((h) => !hasNews(h) && h.coverage !== "unavailable");
  const unavailable = holdings.filter((h) => h.coverage === "unavailable");
  const quietSections = [SECTION_TITLES.company, SECTION_TITLES.sector, SECTION_TITLES.macro].concat(
    commentaryEnabled ? [SECTION_TITLES.commentary] : [],
  );
  return (
    <section aria-labelledby="holdings-heading">
      <h2 id="holdings-heading" className={sectionHeading}>
        {withNews.length === 0 ? "A quiet day for your holdings." : "Your holdings with news"}
      </h2>
      {withNews.length > 0 ? (
        <ul className="flex flex-col gap-14">
          {withNews.map((h) => (
            <HoldingView key={h.symbol} holding={h} commentaryEnabled={commentaryEnabled} asOf={asOf} glossary={glossary} />
          ))}
        </ul>
      ) : null}
      {quiet.length > 0 ? (
        <div className={cn(withNews.length > 0 && "mt-14")}>
          <h3 className="mb-3 text-base font-semibold text-fg">Nothing new today</h3>
          <ul className="grid grid-cols-[repeat(auto-fill,minmax(160px,1fr))] gap-2.5">
            {quiet.map((h) => (
              <li key={h.symbol} className="rounded-xl border border-line bg-card px-4 py-3.5">
                <span className="block font-mono font-semibold text-fg">{h.symbol}</span>
                <span className="block text-xs text-fg-4">Nothing new</span>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-sm text-fg-3">
            Nothing new in {quietSections.join(", ")}.{commentaryEnabled ? "" : ` Market commentary: ${COMMENTARY_COMING_SOON}`}
          </p>
        </div>
      ) : null}
      {unavailable.length > 0 ? (
        <ul className="mt-4 space-y-1 text-sm text-fg-2">
          {unavailable.map((h) => (
            <li key={h.symbol}>
              <span className="font-mono font-semibold text-fg">{h.symbol}</span> (coverage unavailable today; we&apos;ll
              try again next trading day)
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}

const panel = "rounded-[18px] border border-line bg-card p-5 sm:p-6";

/**
 * Story 11.1: "connect the dots" lines at the top of the brief, in the neutral style (no colour or icon that suggests
 * good or bad news). Each links to the holdings it names and to its source.
 */
function Themes({ brief }: { brief: BriefContent }) {
  const themes = shownThemes(brief);
  if (themes.length === 0) return null;
  return (
    <section aria-labelledby="themes-heading" className={panel}>
      <h2 id="themes-heading" className="mb-2 text-xs font-semibold uppercase tracking-[0.08em] text-fg-3">
        Today&apos;s common thread
      </h2>
      <ul className="flex flex-col gap-3.5">
        {themes.map((theme, i) => (
          <li key={i} className="flex flex-col gap-1.5">
            <p className="leading-relaxed text-fg">{theme.text}</p>
            <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] text-fg-3">
              <span>Jump to:</span>
              {theme.symbols.map((symbol) => (
                <a
                  key={symbol}
                  href={`#holding-${symbol}`}
                  className="inline-flex min-h-6 items-center font-mono text-link hover:text-link-hover hover:underline"
                >
                  {symbol}
                </a>
              ))}
            </span>
            <SourceLinks urls={theme.source_urls} />
          </li>
        ))}
      </ul>
    </section>
  );
}

export function BriefView({
  brief,
  commentaryEnabled = false,
  asOf,
  glossary = null,
}: {
  brief: BriefContent;
  commentaryEnabled?: boolean;
  /** The brief's date (YYYY-MM-DD), for the "(older news)" hint on item dates (Story 4.13). */
  asOf?: string;
  /** Story 11.2 "learn as you read": null (the default) renders the page exactly as before. */
  glossary?: BriefGlossary | null;
}) {
  return (
    <article className="space-y-10">
      {/* Order per spec §4.5: intro, your holdings, market overview, coming up, learn a term. Story 11.1 themes lead. */}
      <Themes brief={brief} />
      {brief.intro ? <p className="text-lg leading-relaxed text-fg-2">{brief.intro}</p> : null}

      {brief.holdings.length > 0 ? (
        <FourSectionHoldings
          holdings={brief.holdings}
          commentaryEnabled={commentaryEnabled}
          asOf={asOf}
          glossary={glossary}
        />
      ) : (
        <section aria-labelledby="holdings-heading">
          <h2 id="holdings-heading" className={sectionHeading}>
            {brief.items.length === 0 ? "A quiet day for your holdings." : "Your holdings with news"}
          </h2>
          {brief.items.length === 0 ? (
            <p className="text-fg-2">
              We didn&apos;t find news, SEC filings, or price moves of 1% or more for any of your{" "}
              {brief.quiet_holdings.length || ""} holdings since the last brief. Most days look like this.
            </p>
          ) : (
            <ul className="flex flex-col gap-6">
              {brief.items.map((item, i) => (
                <li
                  key={`${item.symbol}-${i}`}
                  className="rounded-[18px] border border-t-4 border-line-3 border-t-accent bg-card p-5 sm:p-6"
                >
                  <div className="mb-2 flex flex-wrap items-center gap-3">
                    <span className="font-mono text-base font-bold text-fg">{item.symbol}</span>
                    <SignificanceBadge value={item.materiality} />
                  </div>
                  <h3 className="text-base font-semibold text-fg">{item.headline}</h3>
                  {item.body ? <p className="mt-2 leading-relaxed text-fg-2">{item.body}</p> : null}
                  {/* Only non-empty in goal_aware mode (parseBriefContent blanks it in format_only). */}
                  {item.relevance_to_goals.trim() ? (
                    <p className="mt-3 border-l-2 border-accent pl-3 text-sm text-fg-3">
                      <span className="font-medium text-fg">Why it may matter for your goals: </span>
                      {item.relevance_to_goals}
                    </p>
                  ) : null}
                  <SourceLinks urls={item.source_urls} className="mt-3" />
                </li>
              ))}
            </ul>
          )}
          {brief.quiet_holdings.length > 0 ? (
            <div className="mt-6 text-sm text-fg-2">
              <p className="font-medium text-fg">Nothing notable today</p>
              <p className="font-mono">{brief.quiet_holdings.join(", ")}</p>
            </div>
          ) : null}
        </section>
      )}

      {brief.market?.summary ? (
        <section aria-labelledby="market-heading" className={panel}>
          <h2 id="market-heading" className="mb-2 text-xs font-semibold uppercase tracking-[0.08em] text-fg-3">
            Market overview
          </h2>
          <p className="leading-relaxed text-fg">{brief.market.summary}</p>
          <SourceLinks urls={brief.market.source_urls} className="mt-3" />
        </section>
      ) : null}

      {brief.upcoming.length > 0 ? (
        <section aria-labelledby="upcoming-heading">
          <h2 id="upcoming-heading" className={sectionHeading}>
            Coming up
          </h2>
          <ul className="divide-y divide-line rounded-[18px] border border-line bg-card">
            {brief.upcoming.map((e, i) => (
              <li key={`${e.date}-${e.symbol}-${i}`} className="flex flex-wrap gap-x-4 gap-y-1 px-5 py-3.5 text-sm sm:px-6">
                <span className="w-28 shrink-0 text-fg-3">{isIsoDate(e.date) ? formatShortDate(e.date) : e.date}</span>
                {e.symbol ? <span className="w-16 shrink-0 font-mono font-semibold text-fg">{e.symbol}</span> : null}
                <span className="text-fg-2">{e.event}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {brief.learning_note?.term ? (
        <section aria-labelledby="learning-heading" className="rounded-[18px] border border-accent-line bg-accent-soft p-5 sm:p-6">
          <h2 id="learning-heading" className="mb-1 text-xs font-semibold uppercase tracking-[0.08em] text-link">
            Learn a term: {brief.learning_note.term}
          </h2>
          <p className="leading-relaxed text-fg-2">{brief.learning_note.explanation}</p>
        </section>
      ) : null}
    </article>
  );
}
