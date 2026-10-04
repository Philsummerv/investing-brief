"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { setEmailSubscribed, setSmsSubscribed } from "@/lib/actions/profile";
import { EMAIL_CONSENT_TEXT, EMAIL_STOP_CONFIRM_TEXT, SMS_CONSENT_TEXT } from "@/lib/constants";
import { smsEnabled } from "@/lib/flags";
import { Alert, Button, Card, CheckboxRow } from "@/components/ui";

type Confirm = null | "email_stop" | "email_start" | "sms_start";

export function SmsComingSoon() {
  return (
    <div>
      <p className="font-medium text-fg">
        Text alerts <span className="ml-2 rounded-full border border-line-3 px-2 py-0.5 text-xs text-fg-2">Coming soon</span>
      </p>
      <p id="sms-coming-soon" className="mt-1 text-sm text-fg-3">
        We&apos;re finishing carrier registration for text messages. Your brief is always here on the site, and email
        summaries are available now. We won&apos;t sign you up for texts automatically; you&apos;ll choose later.
      </p>
    </div>
  );
}

export function NotificationSettings({
  emailSubscribed,
  emailSuppressed,
  maskedEmail,
  smsSubscribed,
  phone,
  phoneVerified,
}: {
  emailSubscribed: boolean;
  emailSuppressed: boolean;
  maskedEmail: string;
  smsSubscribed: boolean;
  phone: string | null;
  phoneVerified: boolean;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<Confirm>(null);
  const [consent, setConsent] = useState(false);

  const open = (next: Confirm) => {
    setError(null);
    setSaved(null);
    setConsent(false);
    setConfirm(next);
  };

  const run = (fn: () => Promise<{ ok: boolean; error?: string }>, savedMessage: string) => {
    setError(null);
    startTransition(async () => {
      const result = await fn();
      if (!result.ok) {
        setError(result.error ?? "Something went wrong.");
        return;
      }
      setConfirm(null);
      setConsent(false);
      setSaved(savedMessage);
      router.refresh();
    });
  };

  return (
    <Card className="space-y-6">
      {error ? <Alert tone="error">{error}</Alert> : null}
      {saved ? <Alert tone="success">✓ {saved}</Alert> : null}

      <div id="email">
        <p className="font-medium text-fg">Daily brief emails</p>
        <p className="text-sm text-fg-3">A short summary on trading days, with a link to your full brief on the site.</p>
        <p className="mt-1 text-sm text-fg-3">
          {emailSuppressed
            ? `We couldn't deliver to ${maskedEmail}.`
            : emailSubscribed
              ? `On · to ${maskedEmail}`
              : `Off · your briefs are still here on the site.`}
        </p>

        {emailSuppressed ? (
          <p className="mt-2 text-sm text-fg-3">
            Emails can&apos;t be turned back on here. Contact support to fix your address.
          </p>
        ) : emailSubscribed ? (
          confirm === "email_stop" ? (
            <div className="mt-4 space-y-3 rounded-xl border border-line bg-raised p-4">
              <p className="text-sm text-fg">{EMAIL_STOP_CONFIRM_TEXT}</p>
              <div className="flex gap-2">
                <Button variant="danger" disabled={pending} onClick={() => run(() => setEmailSubscribed(false), "Daily brief emails are off.")}>
                  Stop emails
                </Button>
                <Button variant="ghost" onClick={() => setConfirm(null)}>
                  Cancel
                </Button>
              </div>
            </div>
          ) : (
            <Button variant="secondary" className="mt-3" onClick={() => open("email_stop")}>
              Stop daily brief emails
            </Button>
          )
        ) : confirm === "email_start" ? (
          <div className="mt-4 space-y-3 rounded-xl border border-line bg-raised p-4">
            <CheckboxRow label={EMAIL_CONSENT_TEXT} checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            <div className="flex gap-2">
              <Button
                disabled={!consent || pending}
                onClick={() => run(() => setEmailSubscribed(true, consent), "Daily brief emails are on.")}
              >
                Turn emails back on
              </Button>
              <Button variant="ghost" onClick={() => setConfirm(null)}>
                Cancel
              </Button>
            </div>
          </div>
        ) : (
          <Button variant="secondary" className="mt-3" onClick={() => open("email_start")}>
            Turn emails back on
          </Button>
        )}
        <p className="mt-3 text-xs text-fg-3">Account emails, like password resets, always arrive.</p>
      </div>

      <div id="text" className="border-t border-line pt-6">
        {!smsEnabled() ? (
          <SmsComingSoon />
        ) : (
          <>
            <p className="font-medium text-fg">Text messages</p>
            <p className="text-sm text-fg-3">
              {!phone
                ? "No mobile number on file. Add one under delivery preferences."
                : smsSubscribed
                  ? `Texts allowed to ${phone}${phoneVerified ? "" : " (not yet verified — texts start after verification)"}.`
                  : `You've opted out of texts to ${phone}.`}
            </p>
            {phone && smsSubscribed ? (
              <Button
                variant="secondary"
                className="mt-3"
                disabled={pending}
                onClick={() => run(() => setSmsSubscribed(false, false), "Text messages are off.")}
              >
                Stop text messages
              </Button>
            ) : phone && confirm === "sms_start" ? (
              <div className="mt-4 space-y-3 rounded-xl border border-line bg-raised p-4">
                <CheckboxRow label={SMS_CONSENT_TEXT} checked={consent} onChange={(e) => setConsent(e.target.checked)} />
                <div className="flex gap-2">
                  <Button disabled={!consent || pending} onClick={() => run(() => setSmsSubscribed(true, consent), "Text messages are on.")}>
                    Turn on texts
                  </Button>
                  <Button variant="ghost" onClick={() => setConfirm(null)}>
                    Cancel
                  </Button>
                </div>
              </div>
            ) : phone ? (
              <Button variant="secondary" className="mt-3" onClick={() => open("sms_start")}>
                Turn on text messages
              </Button>
            ) : null}
          </>
        )}
      </div>
    </Card>
  );
}
