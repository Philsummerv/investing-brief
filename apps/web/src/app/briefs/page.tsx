import type { Metadata } from "next";
import Link from "next/link";
import { DisclaimerBanner } from "@/components/disclaimer";
import { Card, PageHeader } from "@/components/ui";
import { isBriefViewable, nextWeekdayAfter } from "@/lib/brief-state";
import { loadProfile } from "@/lib/data";
import { formatLongDate, formatShortDate, localDate, timezoneLabel } from "@/lib/dates";
import { formatTime12h, toHHMM } from "@/lib/delivery";
import { requireUser } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Brief archive" };

export default async function BriefsPage() {
  const { supabase, user } = await requireUser("/briefs");
  const [profile, briefsRes] = await Promise.all([
    loadProfile(supabase, user.id),
    // Metadata only; titles are loaded for viewable briefs below so held content never reaches the page.
    supabase
      .from("briefs")
      .select("id,date,status,review_status,release_action")
      .eq("user_id", user.id)
      .order("date", { ascending: false })
      .limit(365),
  ]);
  if (briefsRes.error) throw briefsRes.error;

  const timezone = profile?.timezone ?? "America/New_York";
  const today = localDate(timezone);
  // Rows still being written or reviewed today aren't listed yet; everything else is either a brief or "Unavailable".
  const rows = briefsRes.data
    .filter((b) => isBriefViewable(b) || !(b.date === today && b.status === "draft" && b.review_status === "pending"))
    .map((b) => ({ ...b, viewable: isBriefViewable(b) }));

  const viewableIds = rows.filter((r) => r.viewable).map((r) => r.id);
  const titles = new Map<string, string | null>();
  if (viewableIds.length > 0) {
    const { data } = await supabase.from("briefs").select("id,title").in("id", viewableIds);
    for (const t of data ?? []) titles.set(t.id, t.title);
  }

  const timeLabel = `${formatTime12h(toHHMM(profile?.delivery_time))} ${timezoneLabel(timezone)}`;

  return (
    <>
      <PageHeader title="Brief archive" description="Every brief we've prepared for you." />
      <DisclaimerBanner className="mb-6" />
      {rows.length === 0 ? (
        <Card>
          <p className="text-stone-700">
            No briefs yet. Your first arrives {formatShortDate(nextWeekdayAfter(today))} at {timeLabel}.
          </p>
        </Card>
      ) : (
        <ul className="divide-y divide-stone-200 overflow-hidden rounded-lg border border-stone-200 bg-white">
          {rows.map((b) => (
            <li key={b.id}>
              <Link href={`/briefs/${b.date}`} className="flex items-center justify-between gap-4 px-5 py-4 hover:bg-stone-50">
                <span>
                  <span className="block text-sm text-stone-600">{formatLongDate(b.date)}</span>
                  <span className="block font-medium text-stone-900">
                    {b.viewable ? titles.get(b.id) || "Daily brief" : "Unavailable"}
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
