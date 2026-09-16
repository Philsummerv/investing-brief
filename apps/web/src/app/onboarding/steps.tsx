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
    <ol className="mb-8 flex items-center gap-3 text-sm" aria-label="Onboarding progress">
      {STEPS.map((step, i) => (
        <li key={step.href} className="flex items-center gap-3" aria-current={i === current ? "step" : undefined}>
          <span
            className={cn(
              "flex h-7 w-7 items-center justify-center rounded-full border text-xs font-semibold",
              i < current && "border-emerald-800 bg-emerald-800 text-white",
              i === current && "border-emerald-800 text-emerald-800",
              i > current && "border-stone-300 text-stone-400",
            )}
          >
            {i + 1}
          </span>
          <span className={i === current ? "font-medium text-stone-900" : "text-stone-500"}>{step.label}</span>
          {i < STEPS.length - 1 ? <span aria-hidden className="h-px w-10 bg-stone-300" /> : null}
        </li>
      ))}
    </ol>
  );
}
