import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { BriefDayNotice } from "@/components/brief-status";
import { DisclaimerBanner } from "@/components/disclaimer";
import { Alert, Badge, ButtonLink, Card, PageHeader } from "@/components/ui";
import { parseBriefContent } from "@/lib/brief";
import { briefDayState, nextWeekdayAfter } from "@/lib/brief-state";
import { loadHoldingsData, loadProfile } from "@/lib/data";
import { formatLongDate, formatShortDate, localDate, localTime, timezoneLabel } from "@/lib/dates";
import { personalizationMode, smsEnabled } from "@/lib/flags";
import { CHANNEL_LABELS, formatTime12h, toHHMM } from "@/lib/delivery";
import { LABELS } from "@/lib/questionnaire";
import { requireUser } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Dashboard" };

export default async function DashboardPage() {
  const { supabase, user } = await requireUser("/dashboard");
  const profile = await loadProfile(supabase, user.id);
  if (!profile?.onboarding_done) redirect("/onboarding/holdings");

  const today = localDate(profile.timezone);
  const [{ holdings, watchlist, names }, todayRes, anyViewableRes] = await Promise.all([
    loadHoldingsData(supabase, user.id),
    // Today's day metadata (including a held or in-review brief) comes from brief_day_states(); a plain
    // `briefs` select only returns viewable rows under RLS (CONTRACTS #brief-visibility, arch §16 row 19).
    supabase.rpc("brief_day_states", { p_from: today, p_to: today }),
    // "Has any brief arrived yet": RLS already limits this count to viewable briefs.
    supabase
      .from("briefs")
      .select("id", { count: "exact", head: true })
      .eq("user_id", user.id)
      .in("status", ["ready", "delivered"]),
  ]);
  if (todayRes.error) throw todayRes.error;
  const todayBrief = todayRes.data?.[0] ?? null;
  const state = briefDayState({
    date: today,
    today,
    localTime: localTime(profile.timezone),
    brief: todayBrief,
  });

  // Load content only when today's brief is viewable; held content never reaches the page.
  let content = null;
  let briefTitle: string | null = null;
  if (state.kind === "available" && todayBrief) {
    const { data } = await supabase.from("briefs").select("title,items").eq("id", todayBrief.id).maybeSingle();
    content = data ? parseBriefContent(data.items, personalizationMode()) : null;
    briefTitle = data?.title ?? null;
  }

  const deliveryTime = formatTime12h(toHHMM(profile.delivery_time));
  const timeLabel = `${deliveryTime} ${timezoneLabel(profile.timezone)}`;
  const firstBriefPending = state.kind !== "available" && state.kind !== "held" && !anyViewableRes.count;
  const emailOff = (profile.email_unsubscribed || Boolean(profile.email_suppressed_at)) && !smsEnabled();

  return (
    <div className="space-y-6">
      <PageHeader title="Today" description={formatLongDate(today)} />
      <DisclaimerBanner />

      {emailOff ? (
        <Alert tone="info">
          You&apos;re not receiving briefs by email. They&apos;re still saved in your archive each trading day.{" "}
          <Link href="/settings#email" className="font-medium underline underline-offset-2">
            Turn emails back on
          </Link>
        </Alert>
      ) : null}

      <Card>
        <h2 className="mb-1 text-sm font-semibold uppercase tracking-wide text-stone-600">Today&apos;s brief</h2>
        {state.kind !== "available" ? (
          firstBriefPending ? (
            <p className="text-stone-700">
              {/* Holdings added today are covered from the next trading day (D10). */}
              Your first brief arrives {formatShortDate(nextWeekdayAfter(today))} at {timeLabel}.
            </p>
          ) : (
            <BriefDayNotice state={state} timeLabel={timeLabel} nextDate={nextWeekdayAfter(today)} />
          )
        ) : (
          <div>
            <p className="text-xl font-semibold text-stone-900">
              {content && content.items.length === 0 ? "A quiet day for your holdings." : content?.title || briefTitle || "Your brief"}
            </p>
            {content?.intro ? <p className="mt-2 text-stone-700">{content.intro}</p> : null}
            {content && content.items.length > 0 ? (
              <ul className="mt-4 space-y-2">
                {content.items.slice(0, 3).map((item, i) => (
                  <li key={`${item.symbol}-${i}`} className="text-sm text-stone-700">
                    <span className="mr-2 font-mono font-semibold text-stone-900">{item.symbol}</span>
                    {item.headline}
                  </li>
                ))}
              </ul>
            ) : null}
            <ButtonLink href={`/briefs/${today}`} className="mt-5">
              Read today&apos;s brief
            </ButtonLink>
          </div>
        )}
      </Card>

      <div className="grid gap-6 md:grid-cols-2">
        <Card>
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-sm font-semibold uppercase tracking-wide text-stone-500">Holdings</h2>
            <Link href="/settings#holdings" className="text-sm text-emerald-800 underline underline-offset-2">
              Edit
            </Link>
          </div>
          {holdings.length === 0 ? (
            <p className="text-sm text-stone-500">No holdings yet.</p>
          ) : (
            <ul className="divide-y divide-stone-100">
              {holdings.map((h) => (
                <li key={h.id} className="flex items-center justify-between gap-3 py-2 text-sm">
                  <span className="min-w-0">
                    <span className="font-mono font-semibold">{h.symbol}</span>{" "}
                    <span className="truncate text-stone-500">{names[h.symbol]}</span>
                  </span>
                  <span className="flex shrink-0 items-center gap-2">
                    {personalizationMode() === "goal_aware" ? (
                      <span className="tabular-nums text-stone-700">
                        {h.shares != null ? `${Number(h.shares).toLocaleString("en-US")} sh` : h.weight_pct != null ? `${h.weight_pct}%` : ""}
                      </span>
                    ) : null}
                    <Badge>{LABELS.account_types[h.account_type]}</Badge>
                  </span>
                </li>
              ))}
            </ul>
          )}
          {watchlist.length > 0 ? (
            <p className="mt-4 text-sm text-stone-600">
              Watching: <span className="font-mono">{watchlist.join(", ")}</span>
            </p>
          ) : null}
        </Card>

        <Card>
          <h2 className="mb-4 text-sm font-semibold uppercase tracking-wide text-stone-500">Shortcuts</h2>
          <ul className="space-y-3 text-sm">
            <li>
              <Link href="/briefs" className="font-medium text-emerald-800 underline underline-offset-2">
                Brief archive
              </Link>
              <p className="text-stone-500">Every brief you&apos;ve received, by date.</p>
            </li>
            <li>
              <Link href="/chat" className="font-medium text-emerald-800 underline underline-offset-2">
                Ask about today&apos;s news
              </Link>
              <p className="text-stone-500">Get plain-English explanations of concepts and events.</p>
            </li>
            <li>
              <Link href="/settings" className="font-medium text-emerald-800 underline underline-offset-2">
                Settings
              </Link>
              <p className="text-stone-500">
                Delivery: {CHANNEL_LABELS[profile.delivery_channel]} at {deliveryTime}
              </p>
            </li>
          </ul>
        </Card>
      </div>
    </div>
  );
}
