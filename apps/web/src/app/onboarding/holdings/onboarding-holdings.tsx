"use client";

import { useState } from "react";
import { HoldingsEditor, type HoldingsEditorProps } from "@/components/holdings/holdings-editor";
import { ButtonLink } from "@/components/ui";

export function OnboardingHoldings(props: Omit<HoldingsEditorProps, "onChange">) {
  const [holdingCount, setHoldingCount] = useState(props.initialHoldings.length);
  // The composer needs at least one holding (FR18); a watchlist alone would never produce a brief.
  const canContinue = holdingCount > 0;

  return (
    <>
      <HoldingsEditor {...props} onChange={(counts) => setHoldingCount(counts.holdings)} />
      <div className="mt-8 flex items-center justify-end gap-4">
        {!canContinue ? (
          <p id="continue-reason" className="text-sm text-stone-600">
            Add at least one holding to continue. Watchlist tickers alone aren&apos;t enough for a brief.
          </p>
        ) : null}
        <ButtonLink
          href="/onboarding/questionnaire"
          aria-disabled={!canContinue}
          aria-describedby={canContinue ? undefined : "continue-reason"}
          className={canContinue ? "" : "pointer-events-none opacity-50"}
          tabIndex={canContinue ? undefined : -1}
        >
          Continue
        </ButtonLink>
      </div>
    </>
  );
}
