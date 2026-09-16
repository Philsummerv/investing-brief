import Link from "next/link";
import { DISCLAIMER_LONG, DISCLAIMER_SHORT } from "@/lib/constants";
import { cn } from "@/components/ui";

export function DisclaimerBanner({ className }: { className?: string }) {
  return (
    <div
      role="note"
      // Neutral info styling (spec §5.2): a routine notice, not a warning.
      className={cn("rounded-md border border-slate-200 bg-slate-50 px-4 py-2 text-sm text-slate-800", className)}
    >
      <strong className="font-semibold">{DISCLAIMER_SHORT}</strong>{" "}
      <Link href="/legal/disclaimer" className="underline underline-offset-2">
        Read the full disclaimer
      </Link>
    </div>
  );
}

export function DisclaimerLong({ className }: { className?: string }) {
  return (
    <aside
      aria-label="Disclaimer"
      className={cn("rounded-md border border-stone-200 bg-stone-50 p-4 text-xs leading-relaxed text-stone-600", className)}
    >
      <p className="mb-1 font-semibold uppercase tracking-wide text-stone-700">Disclaimer</p>
      <p>{DISCLAIMER_LONG}</p>
    </aside>
  );
}
