import type { Metadata } from "next";
import { OnboardingHoldings } from "@/app/onboarding/holdings/onboarding-holdings";
import { PageHeader } from "@/components/ui";
import { loadHoldingsData } from "@/lib/data";
import { requireUser } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Add your holdings" };

export default async function HoldingsStepPage() {
  const { supabase, user } = await requireUser("/onboarding/holdings");
  const data = await loadHoldingsData(supabase, user.id);

  return (
    <>
      <PageHeader
        title="What do you own?"
        description="Add the stocks, ETFs and funds you hold so your brief can focus on them. Share counts are optional."
      />
      <OnboardingHoldings initialHoldings={data.holdings} initialWatchlist={data.watchlist} names={data.names} />
    </>
  );
}
