import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { BriefDayNotice } from "@/components/brief-status";
import { ItemDate, SourceLinks } from "@/components/source-links";
import { DisclaimerBanner } from "@/components/disclaimer";
import { Alert, Badge, ButtonLink, Card, PageHeader, linkClass } from "@/components/ui";
import { parseBriefContent } from "@/lib/brief";
import { briefDayState, nextWeekdayAfter } from "@/lib/brief-state";
import { loadHoldingsData, loadProfile } from "@/lib/data";
import { formatLongDate, formatShortDate, localDate, localTime, timezoneLabel } from "@/lib/dates";
import { personalizationMode, smsEnabled } from "@/lib/flags";
import { CHANNEL_LABELS, formatTime12h, toHHMM, usesEmail } from "@/lib/delivery";
import { LABELS } from "@/lib/questionnaire";
import { requireUser } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Dashboard" };

export default async function DashboardPage({ searchParams }: PageProps<"/dashboard">) {
  const { password } = await searchParams;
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
  const emailBlocked = profile.email_unsubscribed || Boolean(profile.email_suppressed_at);
  const emailOff = emailBlocked && !smsEnabled();
  const sendsEmailSummary = !emailBlocked && usesEmail(profile.delivery_channel);

  return (
    <div className="space-y-7">
      <PageHeader
        title="Today"
        description={formatLongDate(today)}
        actions={
          <ButtonLink href="/settings#holdings" variant="secondary">
            Edit holdings
          </ButtonLink>
        }
      />
      <DisclaimerBanner />

      {password === "updated" ? <Alert tone="success">Your password has been updated.</Alert> : null}

      {emailOff ? (
        <Alert tone="info">
          Email summaries are off. Your brief is still here on the site each trading day.{" "}
          <Link href="/settings#email" className={linkClass}>
            Turn email summaries back on
          </Link>
        </Alert>
      ) : null}

      <Card className="flex flex-wrap items-start gap-5 sm:p-7">
        <span aria-hidden className="flex h-12 w-12 shrink-0 items-center justify-center rounded-[14px] bg-accent-soft text-accent">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M4 6h16M4 12h16M4 18h10" />
          </svg>
        </span>
        <div className="min-w-0 flex-1 basis-72">
          <h2 className="mb-1 text-xs font-semibold uppercase tracking-[0.08em] text-fg-3">Today&apos;s brief</h2>
          {state.kind !== "available" ? (
            firstBriefPending ? (
              <>
                <p className="text-fg-2">
                  {/* Holdings added today are covered from the next trading day (D10). */}
                  Your first brief will be ready {formatShortDate(nextWeekdayAfter(today))} by {timeLabel}.
                  {sendsEmailSummary ? " We'll also email you a short summary." : ""}
                </p>
                {sendsEmailSummary ? (
                  <p className="mt-2 text-sm text-fg-3">
                    Using Gmail? Your first email may land in the Promotions tab. Drag it to Primary and click Yes when
                    Gmail asks, so you don&apos;t miss future briefs.
                  </p>
                ) : null}
              </>
            ) : (
              <BriefDayNotice state={state} timeLabel={timeLabel} nextDate={nextWeekdayAfter(today)} />
            )
          ) : (
            <div>
              <p className="text-xl font-semibold text-fg">
                {content && content.items.length === 0 ? "A quiet day for your holdings." : content?.title || briefTitle || "Your brief"}
              </p>
              {content?.intro ? <p className="mt-1.5 text-fg-3">{content.intro}</p> : null}
              {content && content.items.length > 0 ? (
                <ul className="mt-4 space-y-3">
                  {content.items.slice(0, 3).map((item, i) => (
                    <li key={`${item.symbol}-${i}`} className="text-sm text-fg-2">
                      <p>
                        <span className="mr-2 font-mono font-semibold text-fg">{item.symbol}</span>
                        {item.headline}
                      </p>
                      {/* Stories 4.12, 4.13: when it happened and where it came from, like the brief page. */}
                      <div className="mt-1 flex flex-wrap items-center gap-x-3.5 gap-y-1">
                        <ItemDate eventDate={item.event_date} publishedAt={item.published_at} asOf={today} />
                        <SourceLinks urls={item.source_urls} />
                      </div>
                    </li>
                  ))}
                </ul>
              ) : null}
              <ButtonLink href={`/briefs/${today}`} className="mt-5">
                Read today&apos;s brief
              </ButtonLink>
            </div>
          )}
        </div>
      </Card>

      <div className="flex flex-wrap items-start gap-6">
        <section
          aria-labelledby="holdings-title"
          className="min-w-0 flex-[999_1_560px] overflow-hidden rounded-[18px] border border-line bg-card"
        >
          <div className="flex items-center justify-between gap-4 border-b border-line px-5 py-4 sm:px-6">
            <h2 id="holdings-title" className="text-[17px] font-semibold text-fg">
              Holdings
            </h2>
            <span className="text-[13px] text-fg-4">
              {holdings.length} {holdings.length === 1 ? "position" : "positions"}
            </span>
          </div>
          {holdings.length === 0 ? (
            <p className="px-5 py-4 text-sm text-fg-3 sm:px-6">No holdings yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[420px] border-collapse text-sm">
                <thead>
                  <tr className="text-left text-xs uppercase tracking-[0.06em] text-fg-3">
                    <th scope="col" className="px-5 py-3 font-semibold sm:px-6">
                      Symbol
                    </th>
                    {personalizationMode() === "goal_aware" ? (
                      <th scope="col" className="px-2 py-3 text-right font-semibold">
                        Size
                      </th>
                    ) : null}
                    <th scope="col" className="px-5 py-3 font-semibold sm:px-6">
                      Account
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {holdings.map((h) => (
                    <tr key={h.id} className="border-t border-line">
                      <th scope="row" className="px-5 py-3.5 text-left font-normal sm:px-6">
                        <span className="block font-mono font-semibold text-fg">{h.symbol}</span>
                        {names[h.symbol] ? <span className="block text-xs text-fg-4">{names[h.symbol]}</span> : null}
                      </th>
                      {personalizationMode() === "goal_aware" ? (
                        <td className="px-2 py-3.5 text-right font-mono tabular-nums text-fg-2">
                          {h.shares != null ? `${Number(h.shares).toLocaleString("en-US")} sh` : h.weight_pct != null ? `${h.weight_pct}%` : ""}
                        </td>
                      ) : null}
                      <td className="px-5 py-3.5 sm:px-6">
                        <Badge>{LABELS.account_types[h.account_type]}</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {watchlist.length > 0 ? (
            <p className="border-t border-line px-5 py-3.5 text-sm text-fg-3 sm:px-6">
              Watching: <span className="font-mono text-fg-2">{watchlist.join(", ")}</span>
            </p>
          ) : null}
        </section>

        <section
          aria-labelledby="shortcuts-title"
          className="min-w-0 flex-[1_1_320px] rounded-[18px] border border-line bg-card px-5 py-4 sm:px-6"
        >
          <h2 id="shortcuts-title" className="mb-2 text-[17px] font-semibold text-fg">
            Shortcuts
          </h2>
          <ul className="text-sm">
            <li className="border-t border-line py-3">
              <Link href="/briefs" className={linkClass}>
                Brief archive
              </Link>
              <p className="text-fg-4">Every brief we&apos;ve prepared for you, by date.</p>
            </li>
            <li className="border-t border-line py-3">
              <Link href="/chat" className={linkClass}>
                Ask about today&apos;s news
              </Link>
              <p className="text-fg-4">Get plain-English explanations of concepts and events.</p>
            </li>
            <li className="border-t border-line pt-3">
              <Link href="/settings" className={linkClass}>
                Settings
              </Link>
              <p className="text-fg-4">
                {emailOff ? "Notifications: off" : `Notifications: ${CHANNEL_LABELS[profile.delivery_channel]} at ${deliveryTime}`}
              </p>
            </li>
          </ul>
        </section>
      </div>
    </div>
  );
}
