import type { BriefContent, BriefHolding, BriefSectionItem } from "@/lib/brief";
import {
  COMMENTARY_COMING_SOON,
  SECTION_TITLES,
  hasNews,
  hostname,
  importanceLabel,
  keyFiguresLine,
  orderedSections,
  safeUrl,
  significanceLabel,
} from "@/lib/brief";
import { formatShortDate, isIsoDate } from "@/lib/dates";
import { cn } from "@/components/ui";

function SourceLinks({ urls }: { urls: string[] }) {
  const safe = urls.map(safeUrl).filter((u): u is string => Boolean(u));
  if (safe.length === 0) return null;
  return (
    <p className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-stone-500">
      <span>Sources:</span>
      {safe.map((url) => (
        <a key={url} href={url} target="_blank" rel="noopener noreferrer nofollow" className="underline underline-offset-2 hover:text-stone-800">
          {hostname(url)}
        </a>
      ))}
    </p>
  );
}

/**
 * Significance badge (spec §5.2): five neutral squares + a text label, one hue at every level.
 * No red/green/amber, no "Major"/"Critical". Level 0 gets no badge.
 */
function SignificanceBadge({ value }: { value: number }) {
  const level = Math.max(0, Math.min(5, Math.round(value)));
  const label = significanceLabel(level);
  if (!label) return null;
  return (
    <span className="inline-flex items-center gap-2 text-xs text-stone-700">
      <span aria-hidden className="inline-flex gap-0.5">
        {[1, 2, 3, 4, 5].map((i) => (
          <span key={i} className={cn("h-2 w-2 rounded-[1px] border border-stone-600", i <= level && "bg-stone-600")} />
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

/** FR43: "Importance n/5" as plain text in one neutral style for every value; no colour, arrows, or icons. */
function ImportanceLabel({ value }: { value: number | null }) {
  return <span className="text-xs font-medium text-stone-600">{importanceLabel(value)}</span>;
}

function SectionItemView({ item, section }: { item: BriefSectionItem; section: string }) {
  return (
    <li className="border-t border-stone-100 pt-3 first:border-t-0 first:pt-0">
      <p className="font-medium text-stone-900">{item.headline}</p>
      <ImportanceLabel value={item.importance} />
      {item.summary ? (
        <p className="mt-1 leading-relaxed text-stone-700">
          {section === "commentary" && item.attribution ? (
            <span className="font-medium text-stone-800">According to {item.attribution}: </span>
          ) : null}
          {item.summary}
        </p>
      ) : null}
      {section === "macro" && item.link_to_company ? (
        <p className="mt-1 text-sm text-stone-600">
          <span className="font-medium text-stone-800">Link to the company: </span>
          {item.link_to_company}
        </p>
      ) : null}
      <SourceLinks urls={item.source_urls} />
    </li>
  );
}

/** One holding, its four sections in the fixed order (FR42). Headings in order for screen readers (NFR23). */
function HoldingView({ holding, commentaryEnabled }: { holding: BriefHolding; commentaryEnabled: boolean }) {
  const id = `holding-${holding.symbol}`;
  const figures = keyFiguresLine(holding.fundamentals);
  return (
    <li className="rounded-lg border border-stone-200 bg-white p-5" aria-labelledby={id}>
      <h3 id={id} className="font-mono text-base font-semibold text-stone-900">
        {holding.symbol}
      </h3>
      {holding.coverage === "limited" ? <p className="mt-1 text-sm text-stone-600">{LIMITED_NOTE}</p> : null}
      <div className="mt-3 space-y-4">
        {orderedSections(holding).map(({ key, title, items }) => (
          <section key={key} aria-labelledby={`${id}-${key}`}>
            <h4 id={`${id}-${key}`} className="text-sm font-semibold uppercase tracking-wide text-stone-500">
              {title}
            </h4>
            {key === "company" && figures ? (
              <p className="mt-1 text-sm text-stone-700">
                <span className="font-medium text-stone-800">Key figures: </span>
                {figures}
              </p>
            ) : null}
            {key === "commentary" && !commentaryEnabled ? (
              <p className="mt-1 text-sm text-stone-600">{COMMENTARY_COMING_SOON}</p>
            ) : items.length === 0 ? (
              <p className="mt-1 text-sm text-stone-600">Nothing new</p>
            ) : (
              <ul className="mt-2 space-y-3">
                {items.map((item, i) => (
                  <SectionItemView key={`${key}-${i}`} item={item} section={key} />
                ))}
              </ul>
            )}
          </section>
        ))}
      </div>
    </li>
  );
}

/** PRD v0.5 layout (FR27, Story 4.11): holdings with news, then quiet holdings compactly, then unavailable ones. */
function FourSectionHoldings({ holdings, commentaryEnabled }: { holdings: BriefHolding[]; commentaryEnabled: boolean }) {
  const withNews = holdings.filter(hasNews);
  const quiet = holdings.filter((h) => !hasNews(h) && h.coverage !== "unavailable");
  const unavailable = holdings.filter((h) => h.coverage === "unavailable");
  const quietSections = [SECTION_TITLES.company, SECTION_TITLES.sector, SECTION_TITLES.macro].concat(
    commentaryEnabled ? [SECTION_TITLES.commentary] : [],
  );
  return (
    <section aria-labelledby="holdings-heading">
      <h2 id="holdings-heading" className="mb-3 text-sm font-semibold uppercase tracking-wide text-stone-500">
        {withNews.length === 0 ? "A quiet day for your holdings." : "Your holdings with news"}
      </h2>
      {withNews.length > 0 ? (
        <ul className="space-y-4">
          {withNews.map((h) => (
            <HoldingView key={h.symbol} holding={h} commentaryEnabled={commentaryEnabled} />
          ))}
        </ul>
      ) : null}
      {quiet.length > 0 ? (
        <div className="mt-4 text-sm text-stone-700">
          <p className="font-medium">Nothing new today</p>
          <p className="font-mono">{quiet.map((h) => h.symbol).join(", ")}</p>
          <p className="text-stone-600">
            Nothing new in {quietSections.join(", ")}.{commentaryEnabled ? "" : ` Market commentary: ${COMMENTARY_COMING_SOON}`}
          </p>
        </div>
      ) : null}
      {unavailable.length > 0 ? (
        <ul className="mt-3 space-y-1 text-sm text-stone-700">
          {unavailable.map((h) => (
            <li key={h.symbol}>
              <span className="font-mono">{h.symbol}</span> (coverage unavailable today; we&apos;ll try again next
              trading day)
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}

export function BriefView({ brief, commentaryEnabled = false }: { brief: BriefContent; commentaryEnabled?: boolean }) {
  return (
    <article className="space-y-8">
      {/* Order per spec §4.5: intro, your holdings, market overview, coming up, learn a term. */}
      {brief.intro ? <p className="text-lg leading-relaxed text-stone-700">{brief.intro}</p> : null}

      {brief.holdings.length > 0 ? (
        <FourSectionHoldings holdings={brief.holdings} commentaryEnabled={commentaryEnabled} />
      ) : (
        <section aria-labelledby="holdings-heading">
          <h2 id="holdings-heading" className="mb-3 text-sm font-semibold uppercase tracking-wide text-stone-500">
            {brief.items.length === 0 ? "A quiet day for your holdings." : "Your holdings with news"}
          </h2>
          {brief.items.length === 0 ? (
            <p className="text-stone-700">
              We didn&apos;t find news, SEC filings, or price moves of 1% or more for any of your{" "}
              {brief.quiet_holdings.length || ""} holdings since the last brief. Most days look like this.
            </p>
          ) : (
            <ul className="space-y-4">
              {brief.items.map((item, i) => (
                <li key={`${item.symbol}-${i}`} className="rounded-lg border border-stone-200 bg-white p-5">
                  <div className="mb-2 flex flex-wrap items-center gap-2">
                    <span className="font-mono text-sm font-semibold text-stone-900">{item.symbol}</span>
                    <SignificanceBadge value={item.materiality} />
                  </div>
                  <h3 className="text-base font-semibold text-stone-900">{item.headline}</h3>
                  {item.body ? <p className="mt-2 leading-relaxed text-stone-700">{item.body}</p> : null}
                  {/* Only non-empty in goal_aware mode (parseBriefContent blanks it in format_only). */}
                  {item.relevance_to_goals.trim() ? (
                    <p className="mt-3 border-l-2 border-emerald-700 pl-3 text-sm text-stone-600">
                      <span className="font-medium text-stone-800">Why it may matter for your goals: </span>
                      {item.relevance_to_goals}
                    </p>
                  ) : null}
                  <SourceLinks urls={item.source_urls} />
                </li>
              ))}
            </ul>
          )}
          {brief.quiet_holdings.length > 0 ? (
            <div className="mt-4 text-sm text-stone-700">
              <p className="font-medium">Nothing notable today</p>
              <p className="font-mono">{brief.quiet_holdings.join(", ")}</p>
            </div>
          ) : null}
        </section>
      )}

      {brief.market?.summary ? (
        <section aria-labelledby="market-heading" className="rounded-lg border border-stone-200 bg-white p-5">
          <h2 id="market-heading" className="mb-2 text-sm font-semibold uppercase tracking-wide text-stone-500">
            Market overview
          </h2>
          <p className="leading-relaxed text-stone-800">{brief.market.summary}</p>
          <SourceLinks urls={brief.market.source_urls} />
        </section>
      ) : null}

      {brief.upcoming.length > 0 ? (
        <section aria-labelledby="upcoming-heading">
          <h2 id="upcoming-heading" className="mb-3 text-sm font-semibold uppercase tracking-wide text-stone-500">
            Coming up
          </h2>
          <ul className="divide-y divide-stone-100 rounded-lg border border-stone-200 bg-white">
            {brief.upcoming.map((e, i) => (
              <li key={`${e.date}-${e.symbol}-${i}`} className="flex flex-wrap gap-x-4 px-5 py-3 text-sm">
                <span className="w-28 shrink-0 text-stone-500">{isIsoDate(e.date) ? formatShortDate(e.date) : e.date}</span>
                {e.symbol ? <span className="w-16 shrink-0 font-mono font-semibold">{e.symbol}</span> : null}
                <span className="text-stone-700">{e.event}</span>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {brief.learning_note?.term ? (
        <section aria-labelledby="learning-heading" className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-5">
          <h2 id="learning-heading" className="mb-1 text-sm font-semibold uppercase tracking-wide text-emerald-900">
            Learn a term: {brief.learning_note.term}
          </h2>
          <p className="leading-relaxed text-stone-700">{brief.learning_note.explanation}</p>
        </section>
      ) : null}
    </article>
  );
}
