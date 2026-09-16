import Link from "next/link";
import type { BriefDayState } from "@/lib/brief-state";
import { formatShortDate } from "@/lib/dates";

// Copy from docs/front-end-spec.md §11.4. Never renders brief content.

type Props = {
  state: Exclude<BriefDayState, { kind: "available" }>;
  /** e.g. "7:00 AM ET" */
  timeLabel: string;
  /** Next brief date (YYYY-MM-DD), for market-closed copy. */
  nextDate: string;
  /** Viewing a specific archive date rather than "today". */
  archive?: boolean;
};

export function BriefDayNotice({ state, timeLabel, nextDate, archive = false }: Props) {
  switch (state.kind) {
    case "held":
      return (
        <div>
          <p className="text-lg font-semibold text-stone-900">
            {archive ? "This brief is unavailable" : "Today's brief is unavailable"}
          </p>
          <p className="mt-1 text-stone-700">
            Our quality check held this brief back, so it wasn&apos;t sent. Your holdings will be covered again in the next
            brief.
            {state.mayStillArrive ? " If it passes review before noon, it will arrive later this morning." : ""}
          </p>
        </div>
      );
    case "pending":
      return <p className="text-stone-700">Today&apos;s brief arrives at {timeLabel}.</p>;
    case "market_closed":
      return (
        <p className="text-stone-700">
          {archive ? "Markets were closed on this day, so there's no brief." : "Markets are closed today."} Your next brief
          arrives {formatShortDate(nextDate)} at {timeLabel}.
        </p>
      );
    case "future":
      return <p className="text-stone-700">This brief hasn&apos;t been written yet.</p>;
    case "none":
      return (
        <div>
          <p className="text-lg font-semibold text-stone-900">No brief for this day</p>
          <p className="mt-1 text-stone-700">
            Markets may have been closed (for example, a market holiday), or your account didn&apos;t have holdings yet.{" "}
            <Link href="/briefs" className="font-medium text-emerald-800 underline underline-offset-2">
              See all briefs
            </Link>
          </p>
        </div>
      );
  }
}
