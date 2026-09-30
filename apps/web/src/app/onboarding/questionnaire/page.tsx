import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { QuestionnaireForm } from "@/components/questionnaire/questionnaire-form";
import { PageHeader } from "@/components/ui";
import { hasSmsConsent, loadProfile } from "@/lib/data";
import { toHHMM } from "@/lib/delivery";
import { draftFromStored } from "@/lib/questionnaire";
import { isSmsNumberOptedOut } from "@/lib/sms-opt-out";
import { requireUser } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Your preferences" };

export default async function QuestionnaireStepPage() {
  const { supabase, user } = await requireUser("/onboarding/questionnaire");
  const [profile, smsConsent, holdings] = await Promise.all([
    loadProfile(supabase, user.id),
    hasSmsConsent(supabase, user.id),
    supabase.from("holdings").select("id", { count: "exact", head: true }).eq("user_id", user.id),
  ]);
  if (!holdings.count) redirect("/onboarding/holdings");
  // SMS-001: a STOP from the saved number requires consent again. No lookup while SMS is disabled.
  const numberOptedOut = await isSmsNumberOptedOut(profile?.phone_e164);

  return (
    <>
      <PageHeader
        title="Your preferences"
        description="Your answers set the length, tone, and depth of your brief and chat. They're never used to pick what to buy or sell."
      />
      <QuestionnaireForm
        mode="onboarding"
        initialDraft={draftFromStored(profile?.questionnaire)}
        initialDelivery={{
          delivery_channel: profile?.delivery_channel ?? "email",
          delivery_time: toHHMM(profile?.delivery_time),
          // First pass through onboarding: default to the browser's timezone.
          timezone: profile?.onboarding_done ? profile.timezone : null,
          weekend_recap: profile?.weekend_recap ?? false,
          phone: profile?.phone_e164 ?? "",
        }}
        currentSms={
          profile
            ? {
                delivery_channel: profile.delivery_channel,
                phone_e164: profile.phone_e164,
                sms_opted_out: profile.sms_opted_out,
                has_sms_consent: smsConsent,
                number_opted_out: numberOptedOut,
              }
            : null
        }
      />
    </>
  );
}
