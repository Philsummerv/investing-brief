import Link from "next/link";
import { DISCLAIMER_LONG, DISCLAIMER_SHORT } from "@/lib/constants";
import { cn } from "@/components/ui";

export function DisclaimerBanner({ className }: { className?: string }) {
  return (
    <div
      role="note"
      // Neutral info styling (spec §5.2): a routine notice, not a warning.
      className={cn("rounded-xl border border-line bg-card px-4 py-2.5 text-sm text-fg-2", className)}
    >
      <strong className="font-semibold text-fg">{DISCLAIMER_SHORT}</strong>{" "}
      <Link href="/legal/disclaimer" className="text-link underline underline-offset-2 hover:text-link-hover">
        Read the full disclaimer
      </Link>
    </div>
  );
}

export function DisclaimerLong({ className }: { className?: string }) {
  return (
    <aside
      aria-label="Disclaimer"
      className={cn("rounded-xl border border-line bg-sunken p-4 text-[13px] leading-relaxed text-fg-3", className)}
    >
      <p className="mb-1 text-xs font-semibold uppercase tracking-[0.08em] text-fg-2">Disclaimer</p>
      <p>{DISCLAIMER_LONG}</p>
    </aside>
  );
}
