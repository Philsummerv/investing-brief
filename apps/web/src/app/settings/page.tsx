import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { NotificationSettings } from "@/app/settings/notification-settings";
import { HoldingsEditor } from "@/components/holdings/holdings-editor";
import { QuestionnaireForm } from "@/components/questionnaire/questionnaire-form";
import { ButtonLink, PageHeader } from "@/components/ui";
import { hasSmsConsent, loadHoldingsData, loadProfile } from "@/lib/data";
import { toHHMM } from "@/lib/delivery";
import { maskEmail } from "@/lib/mask";
import { draftFromStored } from "@/lib/questionnaire";
import { isSmsNumberOptedOut } from "@/lib/sms-opt-out";
import { requireUser } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Settings" };

export default async function SettingsPage() {
  const { supabase, user } = await requireUser("/settings");
  const [profile, smsConsent, holdingsData] = await Promise.all([
    loadProfile(supabase, user.id),
    hasSmsConsent(supabase, user.id),
    loadHoldingsData(supabase, user.id),
  ]);
  if (!profile) redirect("/onboarding/holdings");
  // SMS-001: a STOP from the saved number requires consent again. No lookup while SMS is disabled.
  const numberOptedOut = await isSmsNumberOptedOut(profile.phone_e164);

  return (
    <div className="mx-auto max-w-4xl space-y-12">
      <PageHeader title="Settings" description={profile.email ?? user.email ?? undefined} />

      <section id="notifications" aria-labelledby="notifications-heading" className="scroll-mt-8">
        <h2 id="notifications-heading" className="mb-4 text-xl font-semibold tracking-[-0.01em] text-fg">
          Notifications
        </h2>
        <NotificationSettings
          emailSubscribed={!profile.email_unsubscribed}
          emailSuppressed={Boolean(profile.email_suppressed_at)}
          maskedEmail={maskEmail(profile.email ?? user.email)}
          smsSubscribed={!profile.sms_opted_out}
          phone={profile.phone_e164}
          phoneVerified={profile.phone_verified}
        />
      </section>

      <section id="preferences" aria-labelledby="preferences-heading" className="scroll-mt-8">
        <h2 id="preferences-heading" className="mb-4 text-xl font-semibold tracking-[-0.01em] text-fg">
          Profile, brief and notification preferences
        </h2>
        <QuestionnaireForm
          mode="settings"
          initialDraft={draftFromStored(profile.questionnaire)}
          initialDelivery={{
            delivery_channel: profile.delivery_channel,
            delivery_time: toHHMM(profile.delivery_time),
            timezone: profile.timezone,
            weekend_recap: profile.weekend_recap,
            phone: profile.phone_e164 ?? "",
          }}
          currentSms={{
            delivery_channel: profile.delivery_channel,
            phone_e164: profile.phone_e164,
            sms_opted_out: profile.sms_opted_out,
            has_sms_consent: smsConsent,
            number_opted_out: numberOptedOut,
          }}
        />
      </section>

      <section id="account" aria-labelledby="account-heading" className="scroll-mt-8">
        <h2 id="account-heading" className="mb-4 text-xl font-semibold tracking-[-0.01em] text-fg">
          Account
        </h2>
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-[18px] border border-line bg-card p-5 sm:p-6">
          <div>
            <p className="font-medium text-fg">Password</p>
            <p className="text-sm text-fg-3">Change the password you use to log in.</p>
          </div>
          <ButtonLink href="/account/reset-password" variant="secondary">
            Change password
          </ButtonLink>
        </div>
      </section>

      <section id="holdings" aria-labelledby="holdings-heading" className="scroll-mt-8">
        <h2 id="holdings-heading" className="mb-4 text-xl font-semibold tracking-[-0.01em] text-fg">
          Holdings and watchlist
        </h2>
        <HoldingsEditor
          initialHoldings={holdingsData.holdings}
          initialWatchlist={holdingsData.watchlist}
          names={holdingsData.names}
        />
      </section>
    </div>
  );
}
