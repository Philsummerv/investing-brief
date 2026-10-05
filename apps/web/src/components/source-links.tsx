import { hostname, publishedLabel, safeUrl } from "@/lib/brief";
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

/** When an item was published ("Oct 2"), in grey. Renders nothing when the date is missing (older briefs). */
export function PublishedDate({ value, className }: { value: string | null | undefined; className?: string }) {
  const label = publishedLabel(value ?? null);
  if (!label) return null;
  return (
    <time dateTime={label.dateTime} className={cn("text-[13px] text-fg-4", className)}>
      <span className="sr-only">Published </span>
      {label.text}
    </time>
  );
}
