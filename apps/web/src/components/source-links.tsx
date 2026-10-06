import { type EventDate, hostname, itemDateLabel, safeUrl } from "@/lib/brief";
import { cn } from "@/components/ui";

/** Links to an item's original sources (publisher host + ↗), opening in a new tab. Used on the brief page and the
 * dashboard's "Today's brief" list (Story 4.12). Only http(s) links are rendered. */
export function SourceLinks({ urls, className }: { urls: string[]; className?: string }) {
  const safe = urls.map(safeUrl).filter((u): u is string => Boolean(u));
  if (safe.length === 0) return null;
  return (
    <span className={cn("flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] text-fg-3", className)}>
      <span>Sources:</span>
      {safe.map((url) => (
        <a
          key={url}
          href={url}
          target="_blank"
          rel="noopener noreferrer nofollow"
          className="inline-flex min-h-6 items-center text-link hover:text-link-hover hover:underline"
        >
          {hostname(url)}
          <span aria-hidden>&nbsp;↗</span>
          <span className="sr-only"> (opens in a new tab)</span>
        </a>
      ))}
    </span>
  );
}

/**
 * When an item happened, in neutral grey (Stories 4.12, 4.13): the event date ("Announced Sep 24", "Happened Sep
 * 2026", "Q3 2026 results", "Scheduled Oct 21"), then the publication date when it differs ("Published Oct 2"), and
 * "(older news)" when the event is more than a week older than the brief. Without an event date, the publication
 * date alone ("Oct 2"); with neither, nothing. Each part keeps to one line and the parts wrap on narrow screens.
 */
export function ItemDate({
  eventDate,
  publishedAt,
  asOf,
  className,
}: {
  eventDate: EventDate | null | undefined;
  publishedAt: string | null | undefined;
  /** The brief's date, YYYY-MM-DD. */
  asOf?: string | null;
  className?: string;
}) {
  const label = itemDateLabel({ event_date: eventDate, published_at: publishedAt }, asOf);
  if (!label) return null;
  const { primary, secondary } = label;
  const primaryText = (
    <>
      {primary.srPrefix ? <span className="sr-only">{primary.srPrefix}</span> : null}
      {primary.text}
    </>
  );
  return (
    <span className={cn("inline-flex flex-wrap items-baseline gap-x-1.5 text-[13px] text-fg-4", className)}>
      {primary.dateTime ? (
        <time dateTime={primary.dateTime} className="whitespace-nowrap">
          {primaryText}
        </time>
      ) : (
        <span className="whitespace-nowrap">{primaryText}</span>
      )}
      {secondary ? (
        <time dateTime={secondary.dateTime} className="whitespace-nowrap">
          <span aria-hidden>·&nbsp;</span>
          {secondary.text}
        </time>
      ) : null}
      {label.older ? <span className="whitespace-nowrap italic">(older news)</span> : null}
    </span>
  );
}
