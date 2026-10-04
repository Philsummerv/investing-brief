import type { Metadata } from "next";
import Link from "next/link";
import { DisclaimerBanner } from "@/components/disclaimer";
import { Card, PageHeader } from "@/components/ui";
import { archiveRange, archiveRows, nextWeekdayAfter } from "@/lib/brief-state";
import { loadProfile } from "@/lib/data";
import { formatLongDate, formatShortDate, localDate, localTime, timezoneLabel } from "@/lib/dates";
import { formatTime12h, toHHMM } from "@/lib/delivery";
import { requireUser } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Brief archive" };

export default async function BriefsPage() {
  const { supabase, user } = await requireUser("/briefs");
  const profile = await loadProfile(supabase, user.id);
  const timezone = profile?.timezone ?? "America/New_York";
  const today = localDate(timezone);

  // Day metadata (including held and in-review days) comes from brief_day_states(), never content; a plain
  // `briefs` select only returns viewable rows under RLS (CONTRACTS #brief-visibility, arch §16 row 19).
  const daysRes = await supabase.rpc("brief_day_states", archiveRange(today));
  if (daysRes.error) throw daysRes.error;
  const rows = archiveRows(daysRes.data ?? [], today, localTime(timezone));

  // Titles only for viewable briefs; RLS returns nothing else, so held content never reaches the page.
  const viewableIds = rows.filter((r) => r.kind === "available").map((r) => r.id);
  const titles = new Map<string, string | null>();
  if (viewableIds.length > 0) {
    const { data } = await supabase.from("briefs").select("id,title").in("id", viewableIds);
    for (const t of data ?? []) titles.set(t.id, t.title);
  }

  const timeLabel = `${formatTime12h(toHHMM(profile?.delivery_time))} ${timezoneLabel(timezone)}`;

  return (
    <div className="mx-auto max-w-4xl">
      <PageHeader title="Brief archive" description="Every brief we've prepared for you." />
      <DisclaimerBanner className="mb-6" />
      {rows.length === 0 ? (
        <Card>
          <p className="text-fg-2">
            No briefs yet. Your first will be ready {formatShortDate(nextWeekdayAfter(today))} by {timeLabel}.
          </p>
        </Card>
      ) : (
        <ul className="divide-y divide-line overflow-hidden rounded-[18px] border border-line bg-card">
          {rows.map((b) => (
            <li key={b.id}>
              <Link href={`/briefs/${b.date}`} className="flex min-h-16 items-center justify-between gap-4 px-5 py-4 transition-colors hover:bg-hover sm:px-6">
                <span>
                  <span className="block text-[13px] text-fg-3">{formatLongDate(b.date)}</span>
                  <span className="block font-medium text-fg">
                    {b.kind === "available"
                      ? titles.get(b.id) || "Daily brief"
                      : b.kind === "delayed"
                        ? "Delayed"
                        : "Unavailable"}
                  </span>
                </span>
                <span aria-hidden className="text-fg-4">
                  →
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
