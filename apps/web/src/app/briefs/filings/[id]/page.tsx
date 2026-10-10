import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import type { ReactNode } from "react";
import { DisclaimerBanner, DisclaimerLong } from "@/components/disclaimer";
import { Card, ImportancePill } from "@/components/ui";
import { filingChangePath, hostname, importanceLabel, safeUrl } from "@/lib/brief";
import {
  CHANGE_KIND_LABELS,
  FILING_SECTION_TITLES,
  changesBySection,
  filingLabel,
  parseFilingChangeSummary,
} from "@/lib/filing-changes";
import { filingChangesVisibleTo } from "@/lib/flags";
import { createAdminClient } from "@/lib/supabase/admin";
import { requireUser } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "What changed in a filing" };

function ExternalLink({ href, children }: { href: string; children: ReactNode }) {
  const url = safeUrl(href);
  if (!url) return <>{children}</>;
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer nofollow"
      className="inline-flex min-h-6 items-center text-link hover:text-link-hover hover:underline"
    >
      {children}
      <span aria-hidden>&nbsp;↗</span>
      <span className="sr-only"> (opens {hostname(url)} in a new tab)</span>
    </a>
  );
}

/**
 * Story 8.2: one shared, cited summary of what a company changed between a new 10-K or 10-Q and the earlier filing it
 * is compared with. Reached from the Company item in a brief.
 *
 * QA S2: `filing_changes` is service-role only, so no signed-in user can list it through the API. This page reads one
 * row on the server, and only when (1) the switches let this reader see the feature (`filingChangesVisibleTo`: everyone
 * with FILING_CHANGES_ENABLED, otherwise ADMIN_EMAILS with FILING_CHANGES_FOUNDER_PREVIEW) and (2) the reader holds or
 * watches the stock. Anything else is a 404 (docs/CONTRACTS.md#filing-changes).
 */
export default async function FilingChangePage({ params }: PageProps<"/briefs/filings/[id]">) {
  const { id } = await params;
  const path = filingChangePath(id);
  if (!path) notFound();

  const { supabase, user } = await requireUser(path);
  if (!filingChangesVisibleTo(user.email)) notFound();

  const { data, error } = await createAdminClient()
    .from("filing_changes")
    .select("symbol,summary")
    .eq("id", id.toLowerCase())
    .eq("status", "ready")
    .maybeSingle();
  if (error) {
    console.error("filing_changes read failed", error.message);
    notFound();
  }
  if (!data) notFound();

  // The reader's own holdings and watchlist (RLS limits both to their rows).
  const [held, watched] = await Promise.all([
    supabase.from("holdings").select("symbol").eq("user_id", user.id).eq("symbol", data.symbol).limit(1),
    supabase.from("watchlist").select("symbol").eq("user_id", user.id).eq("symbol", data.symbol).limit(1),
  ]);
  if (!held.data?.length && !watched.data?.length) notFound();

  const summary = parseFilingChangeSummary(data.summary);
  if (!summary) notFound();

  const groups = changesBySection(summary);
  const compared = summary.sections_compared.map((key) => FILING_SECTION_TITLES[key]).join(", ");
  const restructured = summary.sections_restructured.map((key) => FILING_SECTION_TITLES[key]).join(", ");

  return (
    <div className="mx-auto max-w-3xl">
      <Link href="/briefs" className="inline-flex min-h-11 items-center text-sm text-fg-3 hover:text-fg">
        ← All briefs
      </Link>
      <header className="mb-6 mt-1">
        <p className="text-sm text-fg-3">
          <span className="font-mono font-semibold text-fg-2">{summary.symbol}</span> · What changed in{" "}
          {filingLabel(summary.filing)}
        </p>
        <h1 className="mt-2 text-[26px] font-bold leading-[1.15] tracking-[-0.02em] text-fg sm:text-[34px]">
          {summary.headline}
        </h1>
      </header>
      <DisclaimerBanner className="mb-8" />

      <Card className="space-y-4">
        {summary.overview ? <p className="text-lg leading-relaxed text-fg-2">{summary.overview}</p> : null}
        <ImportancePill label={importanceLabel(summary.importance)} />
        <dl className="grid gap-x-4 gap-y-1.5 text-sm sm:grid-cols-[auto_1fr]">
          <dt className="text-fg-3">New filing</dt>
          <dd>
            <ExternalLink href={summary.filing.url}>{filingLabel(summary.filing)}</ExternalLink>
          </dd>
          <dt className="text-fg-3">Compared with</dt>
          <dd>
            <ExternalLink href={summary.prior.url}>{filingLabel(summary.prior)}</ExternalLink>
          </dd>
        </dl>
        <p className="text-sm text-fg-3">
          This page describes what the company changed in the text of its filing, in its own sections. It doesn&apos;t
          say whether a change is good or bad for the company or its stock.
        </p>
      </Card>

      <div className="mt-10 space-y-10">
        {groups.map((group) => (
          <section key={group.key} aria-labelledby={`section-${group.key}`}>
            <h2 id={`section-${group.key}`} className="mb-4 text-lg font-semibold text-fg">
              {group.title}
            </h2>
            <ul className="flex flex-col gap-4">
              {group.changes.map((change, i) => (
                <li key={`${group.key}-${i}`} className="rounded-[18px] border border-line bg-card p-5 sm:p-6">
                  <p className="text-xs font-semibold uppercase tracking-[0.08em] text-fg-3">
                    {CHANGE_KIND_LABELS[change.kind]}
                  </p>
                  <p className="mt-1.5 leading-relaxed text-fg">{change.summary}</p>
                  {change.cites.length > 0 ? (
                    <ul className="mt-3 flex flex-col gap-1 text-[13px] text-fg-3">
                      {change.cites.map((cite) => (
                        <li key={cite.filing}>
                          {cite.filing === "new" ? "In the new filing: " : "In the earlier filing: "}
                          <ExternalLink href={cite.url}>{cite.section_title || group.title}</ExternalLink>
                        </li>
                      ))}
                    </ul>
                  ) : null}
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>

      <div className="mt-10 space-y-1.5 text-sm text-fg-3">
        {compared ? <p>Sections compared: {compared}.</p> : null}
        {restructured ? (
          <p>Not compared because their layout changed too much between the two filings: {restructured}.</p>
        ) : null}
        {summary.figures_only_updates > 0 ? (
          <p>
            {summary.figures_only_updates === 1
              ? "1 paragraph changed only its figures or dates (for example, the latest quarter's results); it isn't listed."
              : `${summary.figures_only_updates} paragraphs changed only their figures or dates (for example, the latest quarter's results); they aren't listed.`}
          </p>
        ) : null}
        {summary.truncated ? (
          <p>Some sections had more changes than we summarize; the filings themselves have every change.</p>
        ) : null}
      </div>

      <DisclaimerLong className="mt-8" />
    </div>
  );
}
