import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { BriefDayNotice } from "@/components/brief-status";
import { type BriefGlossary, BriefView } from "@/components/brief-view";
import { DisclaimerBanner, DisclaimerLong } from "@/components/disclaimer";
import { Badge, Card, buttonClass } from "@/components/ui";
import { parseBriefContent } from "@/lib/brief";
import { briefDayState, nextWeekdayAfter } from "@/lib/brief-state";
import { loadProfile } from "@/lib/data";
import { formatLongDate, isIsoDate, localDate, localTime, timezoneLabel } from "@/lib/dates";
import { formatTime12h, toHHMM } from "@/lib/delivery";
import { commentaryEnabled, glossaryVisibleTo, personalizationMode } from "@/lib/flags";
import { glossaryLevel, termExplanationsOn } from "@/lib/glossary";
import { GLOSSARY_APPROVED } from "@/lib/glossary-data";
import { requireUser } from "@/lib/supabase/server";

export async function generateMetadata({ params }: PageProps<"/briefs/[date]">): Promise<Metadata> {
  const { date } = await params;
  return { title: isIsoDate(date) ? `Brief for ${formatLongDate(date)}` : "Brief" };
}

export default async function BriefPage({ params }: PageProps<"/briefs/[date]">) {
  const { date } = await params;
  if (!isIsoDate(date)) notFound();

  const { supabase, user } = await requireUser(`/briefs/${date}`);
  // Day metadata (including held and in-review days) comes from brief_day_states(); a plain `briefs`
  // select only returns viewable rows under RLS (CONTRACTS #brief-visibility).
  const [profile, dayRes] = await Promise.all([
    loadProfile(supabase, user.id),
    supabase.rpc("brief_day_states", { p_from: date, p_to: date }),
  ]);
  if (dayRes.error) throw dayRes.error;
  const day = dayRes.data?.[0] ?? null;

  const timezone = profile?.timezone ?? "America/New_York";
  const today = localDate(timezone);
  const state = briefDayState({ date, today, localTime: localTime(timezone), brief: day });

  // Content is fetched only for viewable briefs; held (flagged/discarded/in review) content is never loaded.
  let content = null;
  let title: string | null = null;
  let markdown: string | null = null;
  if (state.kind === "available" && day) {
    const { data, error } = await supabase
      .from("briefs")
      .select("title,items,markdown")
      .eq("id", day.id)
      .maybeSingle();
    if (error) throw error;
    if (data) {
      content = parseBriefContent(data.items, personalizationMode());
      title = data.title;
      markdown = data.markdown;
    }
  }
  // Story 11.2: term explanations for readers the switches allow, unless they turned them off in Settings. Company
  // names (QA M4) keep a name like "Beta Technologies" from being marked as a term.
  let glossary: BriefGlossary | null = null;
  if (content && glossaryVisibleTo(user.email, GLOSSARY_APPROVED) && termExplanationsOn(profile?.questionnaire)) {
    const symbols = content.holdings.map((h) => h.symbol);
    const names: Record<string, string> = {};
    if (symbols.length > 0) {
      const { data } = await supabase.from("securities").select("symbol,name").in("symbol", symbols);
      for (const s of data ?? []) names[s.symbol] = s.name;
    }
    glossary = { level: glossaryLevel(profile?.questionnaire), names };
  }
  // Released after a quality-check hold (spec §11.4 "Released late").
  const releasedLate = state.kind === "available" && day?.review_status === "flagged" && day.release_action === "release";

  return (
    <div className="mx-auto max-w-4xl">
      <Link href="/briefs" className="inline-flex min-h-11 items-center text-sm text-fg-3 hover:text-fg">
        ← All briefs
      </Link>
      <header className="mb-6 mt-1">
        <p className="text-sm text-fg-3">{formatLongDate(date)}</p>
        {releasedLate ? <Badge className="mt-2 mb-1">Delayed for an extra quality check</Badge> : null}
        <h1 className="mt-2 text-[30px] font-bold leading-[1.1] tracking-[-0.025em] text-fg sm:text-[40px]">
          {content?.title || title || `Your brief for ${formatLongDate(date)}`}
        </h1>
      </header>
      <DisclaimerBanner className="mb-10" />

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
        <BriefView brief={content} commentaryEnabled={commentaryEnabled()} asOf={date} glossary={glossary} />
      ) : markdown ? (
        // Fallback for briefs without structured items. Rendered as plain text, never as HTML.
        <div className="whitespace-pre-wrap rounded-[18px] border border-line bg-card p-6 leading-relaxed text-fg-2">
          {markdown}
        </div>
      ) : (
        <p className="text-fg-3">This brief has no content.</p>
      )}

      {state.kind === "available" ? (
        <div className="mt-12">
          <Link href="/chat" className={buttonClass("secondary")}>
            Ask about this brief
          </Link>
        </div>
      ) : null}

      <DisclaimerLong className="mt-8" />
    </div>
  );
}
