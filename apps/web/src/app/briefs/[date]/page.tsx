import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { BriefDayNotice } from "@/components/brief-status";
import { BriefView } from "@/components/brief-view";
import { DisclaimerBanner, DisclaimerLong } from "@/components/disclaimer";
import { Card } from "@/components/ui";
import { parseBriefContent } from "@/lib/brief";
import { briefDayState, nextWeekdayAfter } from "@/lib/brief-state";
import { loadProfile } from "@/lib/data";
import { formatLongDate, isIsoDate, localDate, localTime, timezoneLabel } from "@/lib/dates";
import { formatTime12h, toHHMM } from "@/lib/delivery";
import { personalizationMode } from "@/lib/flags";
import { requireUser } from "@/lib/supabase/server";

export async function generateMetadata({ params }: PageProps<"/briefs/[date]">): Promise<Metadata> {
  const { date } = await params;
  return { title: isIsoDate(date) ? `Brief for ${formatLongDate(date)}` : "Brief" };
}

export default async function BriefPage({ params }: PageProps<"/briefs/[date]">) {
  const { date } = await params;
  if (!isIsoDate(date)) notFound();

  const { supabase, user } = await requireUser(`/briefs/${date}`);
  const [profile, metaRes] = await Promise.all([
    loadProfile(supabase, user.id),
    supabase
      .from("briefs")
      .select("id,status,review_status,release_action")
      .eq("user_id", user.id)
      .eq("date", date)
      .maybeSingle(),
  ]);
  if (metaRes.error) throw metaRes.error;

  const timezone = profile?.timezone ?? "America/New_York";
  const today = localDate(timezone);
  const state = briefDayState({ date, today, localTime: localTime(timezone), brief: metaRes.data });

  // Content is fetched only for viewable briefs; held (flagged/discarded) content is never loaded.
  let content = null;
  let title: string | null = null;
  let markdown: string | null = null;
  if (state.kind === "available" && metaRes.data) {
    const { data, error } = await supabase.from("briefs").select("title,items,markdown").eq("id", metaRes.data.id).single();
    if (error) throw error;
    content = parseBriefContent(data.items, personalizationMode());
    title = data.title;
    markdown = data.markdown;
  }

  return (
    <div className="mx-auto max-w-3xl">
      <Link href="/briefs" className="text-sm text-stone-600 hover:text-stone-900">
        ← All briefs
      </Link>
      <header className="mb-6 mt-3">
        <p className="text-sm text-stone-600">{formatLongDate(date)}</p>
        <h1 className="text-3xl font-semibold tracking-tight text-stone-900">
          {content?.title || title || `Your brief for ${formatLongDate(date)}`}
        </h1>
      </header>
      <DisclaimerBanner className="mb-8" />

      {state.kind !== "available" ? (
        <Card>
          <BriefDayNotice
            archive={date !== today}
            state={state}
            timeLabel={`${formatTime12h(toHHMM(profile?.delivery_time))} ${timezoneLabel(timezone)}`}
            nextDate={nextWeekdayAfter(date)}
          />
        </Card>
      ) : content ? (
        <BriefView brief={content} />
      ) : markdown ? (
        // Fallback for briefs without structured items. Rendered as plain text, never as HTML.
        <div className="whitespace-pre-wrap rounded-lg border border-stone-200 bg-white p-6 leading-relaxed text-stone-800">
          {markdown}
        </div>
      ) : (
        <p className="text-stone-600">This brief has no content.</p>
      )}

      {state.kind === "available" ? (
        <div className="mt-10 text-sm">
          <Link href="/chat" className="font-medium text-emerald-800 underline underline-offset-2">
            Ask about this brief
          </Link>
        </div>
      ) : null}

      <DisclaimerLong className="mt-8" />
    </div>
  );
}
