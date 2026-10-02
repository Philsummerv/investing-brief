"use client";

import { usePathname } from "next/navigation";
import { cn } from "@/components/ui";

const STEPS = [
  { href: "/onboarding/holdings", label: "Holdings" },
  { href: "/onboarding/questionnaire", label: "Preferences" },
];

export function OnboardingSteps() {
  const pathname = usePathname();
  const current = Math.max(
    0,
    STEPS.findIndex((s) => pathname.startsWith(s.href)),
  );

  return (
    <ol className="mb-8 flex flex-wrap items-center gap-2 text-[13px]" aria-label="Onboarding progress">
      {STEPS.map((step, i) => (
        <li
          key={step.href}
          aria-current={i === current ? "step" : undefined}
          className={cn(
            "rounded-full px-3 py-1.5",
            i === current ? "bg-accent-soft font-semibold text-link" : "border border-line-2 text-fg-3",
          )}
        >
          <span className="font-mono">{i + 1}</span> · {step.label}
          {i < current ? <span className="sr-only"> (done)</span> : null}
        </li>
      ))}
    </ol>
  );
}
