"use client";

import { useRouter } from "next/navigation";
import { useState, useSyncExternalStore, useTransition, type ReactNode } from "react";
import { saveProfile } from "@/lib/actions/profile";
import { SMS_CONSENT_TEXT, SMS_NUMBER_OPTED_OUT_TEXT } from "@/lib/constants";
import {
  CHANNEL_LABELS,
  DELIVERY_CHANNELS,
  defaultDeliveryTime,
  deliverySchema,
  deliveryTimeOptions,
  earliestDeliveryTime,
  formatTime12h,
  isAllowedDeliveryTime,
  latestDeliveryTime,
  normalizePhone,
  showNumberOptedOutNotice,
  smsConsentRequired,
  US_TIMEZONES,
  usesSms,
  type Channel,
  type CurrentSms,
} from "@/lib/delivery";
import { personalizationMode, smsEnabled } from "@/lib/flags";
import {
  ACCOUNT_TYPES,
  BRIEF_LENGTHS,
  buildQuestionnaire,
  CHAT_FOCUSES,
  CHAT_STYLES,
  computeRiskScore,
  DRAWDOWN_REACTIONS,
  EXPERIENCE_LEVELS,
  GOALS,
  INTERESTS,
  LABELS,
  LIKERT_LABELS,
  RISK_QUESTIONS,
  riskScoreLabel,
  TIME_HORIZONS,
  TONES,
  type QuestionnaireDraft,
} from "@/lib/questionnaire";
import { CheckboxCards, Fieldset, RadioCards } from "@/components/questionnaire/fields";
import { Alert, Button, Card, CheckboxRow, cn, Field, Input, Select, Textarea } from "@/components/ui";

export type DeliveryFormState = {
  delivery_channel: Channel;
  delivery_time: string;
  /** null = use the browser's timezone */
  timezone: string | null;
  weekend_recap: boolean;
  phone: string;
};

/** Saved SMS state; `number_opted_out` comes from `sms_number_opted_out` on the server (SMS-001). */
export type CurrentSmsState = CurrentSms;

type Props = {
  mode: "onboarding" | "settings";
  initialDraft: QuestionnaireDraft;
  initialDelivery: DeliveryFormState;
  currentSms: CurrentSmsState | null;
};

const subscribeNoop = () => () => {};
function useBrowserTimezone(): string | null {
  return useSyncExternalStore(
    subscribeNoop,
    () => Intl.DateTimeFormat().resolvedOptions().timeZone,
    () => null,
  );
}

type StepId = "goals" | "risk" | "experience" | "preferences" | "delivery";
// Spec §3.3: format_only is 3 sub-steps (About you, Your brief and chat, Notifications); goal_aware adds 2 first.
const ALL_STEPS: { id: StepId; title: string }[] = [
  { id: "goals", title: "Goals" },
  { id: "risk", title: "Risk" },
  { id: "experience", title: "About you" },
  { id: "preferences", title: "Your brief and chat" },
  { id: "delivery", title: "Notifications" },
];
/** Steps that collect goal/risk fields; only shown in goal_aware mode. */
const GOAL_STEPS: StepId[] = ["goals", "risk"];

export function QuestionnaireForm({ mode, initialDraft, initialDelivery, currentSms }: Props) {
  const router = useRouter();
  const browserTz = useBrowserTimezone();
  const personalization = personalizationMode();
  const sms = smsEnabled();
  const steps = personalization === "goal_aware" ? ALL_STEPS : ALL_STEPS.filter((s) => !GOAL_STEPS.includes(s.id));
  const channelLabels = sms
    ? CHANNEL_LABELS
    : { ...CHANNEL_LABELS, sms: `${CHANNEL_LABELS.sms} — Coming soon`, both: `${CHANNEL_LABELS.both} — Coming soon` };

  const [draft, setDraft] = useState(initialDraft);
  const [delivery, setDelivery] = useState<DeliveryFormState>(() => {
    // A stored SMS channel can't be kept while SMS is switched off.
    const channel: Channel = !sms && usesSms(initialDelivery.delivery_channel) ? "email" : initialDelivery.delivery_channel;
    // Times saved before the 07:00/08:00–21:00 window existed snap to the default.
    const time = isAllowedDeliveryTime(channel, initialDelivery.delivery_time)
      ? initialDelivery.delivery_time
      : defaultDeliveryTime(channel);
    return { ...initialDelivery, delivery_channel: channel, delivery_time: time };
  });
  const [smsConsent, setSmsConsent] = useState(false);
  const [stepIndex, setStepIndex] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [pending, startTransition] = useTransition();

  const set = <K extends keyof QuestionnaireDraft>(key: K, value: QuestionnaireDraft[K]) => {
    setSaved(false);
    setDraft((d) => ({ ...d, [key]: value }));
  };
  const setDel = <K extends keyof DeliveryFormState>(key: K, value: DeliveryFormState[K]) => {
    setSaved(false);
    setDelivery((d) => ({ ...d, [key]: value }));
  };

  /** Switching channels moves an untouched default time (07:00 email / 08:00 SMS) or a disallowed one. */
  function changeChannel(channel: Channel) {
    setSaved(false);
    setDelivery((d) => {
      const keepTime =
        d.delivery_time !== defaultDeliveryTime(d.delivery_channel) && isAllowedDeliveryTime(channel, d.delivery_time);
      return {
        ...d,
        delivery_channel: channel,
        delivery_time: keepTime ? d.delivery_time : defaultDeliveryTime(channel),
      };
    });
  }

  const timezone = delivery.timezone ?? browserTz ?? "America/New_York";
  const timezoneOptions: string[] = [...US_TIMEZONES];
  if (!timezoneOptions.includes(timezone)) timezoneOptions.unshift(timezone);

  const phoneE164 = normalizePhone(delivery.phone);
  const nextSms = { delivery_channel: delivery.delivery_channel, phone_e164: phoneE164 };
  const needsSmsConsent = smsConsentRequired(nextSms, currentSms);
  const numberOptedOut = showNumberOptedOutNotice(nextSms, currentSms);

  function deliveryPayload() {
    return {
      delivery_channel: delivery.delivery_channel,
      delivery_time: delivery.delivery_time,
      timezone,
      weekend_recap: delivery.weekend_recap,
      // A hidden, invalid number (email-only delivery) is dropped rather than blocking the save.
      phone_e164: phoneE164,
      sms_consent: smsConsent,
    };
  }

  /** Returns an error message for a step, or null if it's complete. */
  function validateStep(id: StepId): string | null {
    switch (id) {
      case "goals": {
        if (draft.goals.length === 0) return "Pick at least one goal.";
        if (draft.goals.includes("specific_target")) {
          const year = Number.parseInt(draft.target_year, 10);
          const now = new Date().getFullYear();
          if (!draft.target_description.trim()) return "Describe your specific target.";
          if (!Number.isInteger(year) || year < now || year > now + 80) return "Enter a target year in the future.";
        }
        if (!draft.time_horizon) return "Choose a time horizon.";
        return null;
      }
      case "risk":
        if (draft.risk_answers.some((a) => a == null)) return "Answer all five statements.";
        if (!draft.drawdown_reaction) return "Tell us how you'd react to a 20% drop.";
        return null;
      case "experience":
        return draft.experience ? null : "Choose your experience level.";
      case "delivery": {
        if (usesSms(delivery.delivery_channel) && delivery.phone.trim() && !phoneE164) return "Enter a valid mobile number, e.g. (415) 555-0123.";
        const parsed = deliverySchema.safeParse(deliveryPayload());
        if (!parsed.success) return parsed.error.issues[0].message;
        if (needsSmsConsent && !smsConsent) return "Please agree to receive text messages, or choose email delivery.";
        return null;
      }
      default:
        return null;
    }
  }

  function submit() {
    setError(null);
    for (const step of steps) {
      const message = validateStep(step.id);
      if (message) {
        setError(message);
        if (mode === "onboarding") setStepIndex(steps.indexOf(step));
        return;
      }
    }
    const questionnaire = buildQuestionnaire(draft, personalization);
    if (!questionnaire.success) {
      setError(questionnaire.error.issues[0].message);
      return;
    }
    startTransition(async () => {
      const result = await saveProfile({
        questionnaire: questionnaire.data,
        delivery: deliveryPayload(),
        completeOnboarding: mode === "onboarding",
      });
      if (!result.ok) {
        setError(result.error);
        return;
      }
      if (mode === "onboarding") {
        router.push("/dashboard");
      } else {
        setSaved(true);
        setSmsConsent(false);
        router.refresh();
      }
    });
  }

  function next() {
    const message = validateStep(steps[stepIndex].id);
    if (message) {
      setError(message);
      return;
    }
    setError(null);
    setStepIndex((i) => Math.min(i + 1, steps.length - 1));
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  const answeredAll = draft.risk_answers.every((a) => a != null);
  const riskScore = answeredAll ? computeRiskScore(draft.risk_answers as number[]) : null;

  const sections: Record<StepId, ReactNode> = {
    goals: (
      <div className="space-y-8">
        <Fieldset legend="What are your investing goals?" description="Pick all that apply.">
          <CheckboxCards name="goals" options={GOALS} labels={LABELS.goals} value={draft.goals} onChange={(v) => set("goals", v)} />
        </Fieldset>
        {draft.goals.includes("specific_target") ? (
          <div className="grid gap-4 sm:grid-cols-[1fr_10rem]">
            <Field label="What's the target?" htmlFor="target-description">
              <Input
                id="target-description"
                placeholder="e.g. Down payment on a house"
                maxLength={200}
                value={draft.target_description}
                onChange={(e) => set("target_description", e.target.value)}
              />
            </Field>
            <Field label="Target year" htmlFor="target-year">
              <Input
                id="target-year"
                type="number"
                inputMode="numeric"
                placeholder="2030"
                value={draft.target_year}
                onChange={(e) => set("target_year", e.target.value)}
              />
            </Field>
          </div>
        ) : null}
        <Fieldset legend="When do you expect to need most of this money?">
          <RadioCards
            name="time_horizon"
            options={TIME_HORIZONS}
            labels={LABELS.time_horizon}
            value={draft.time_horizon}
            onChange={(v) => set("time_horizon", v)}
            columns={3}
          />
        </Fieldset>
      </div>
    ),
    risk: (
      <div className="space-y-8">
        <Fieldset legend="How much do you agree with each statement?">
          <div className="space-y-5">
            {RISK_QUESTIONS.map((question, qi) => (
              <div key={question} role="radiogroup" aria-label={question}>
                <p className="mb-2 text-sm text-fg">
                  {qi + 1}. {question}
                </p>
                <div className="grid grid-cols-5 gap-1">
                  {LIKERT_LABELS.map((label, li) => {
                    const value = li + 1;
                    const checked = draft.risk_answers[qi] === value;
                    return (
                      <label
                        key={label}
                        className={cn(
                          "flex cursor-pointer flex-col items-center gap-1 rounded-xl border px-1 py-2 text-center text-xs",
                          checked ? "border-accent bg-accent-soft text-fg" : "border-line text-fg-3 hover:border-line-3",
                        )}
                      >
                        <input
                          type="radio"
                          name={`risk-${qi}`}
                          value={value}
                          checked={checked}
                          onChange={() => set("risk_answers", draft.risk_answers.map((a, i) => (i === qi ? value : a)))}
                          className="h-4 w-4 accent-accent"
                        />
                        {label}
                      </label>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        </Fieldset>
        <Fieldset legend="If your portfolio fell 20% in a month, what would you most likely do?">
          <RadioCards
            name="drawdown_reaction"
            options={DRAWDOWN_REACTIONS}
            labels={LABELS.drawdown_reaction}
            value={draft.drawdown_reaction}
            onChange={(v) => set("drawdown_reaction", v)}
            columns={2}
          />
        </Fieldset>
        {riskScore ? (
          <p className="text-sm text-fg-3">
            Your risk comfort score: <strong className="text-fg">{riskScore} / 5</strong> ({riskScoreLabel(riskScore)}).
            We use this only to frame explanations. It never decides what anyone should buy or sell.
          </p>
        ) : null}
      </div>
    ),
    experience: (
      <div className="space-y-8">
        <Fieldset legend="How experienced are you with investing?" description="This sets how much we explain in your brief and chat.">
          <RadioCards
            name="experience"
            options={EXPERIENCE_LEVELS}
            labels={LABELS.experience}
            value={draft.experience}
            onChange={(v) => set("experience", v)}
          />
        </Fieldset>
        <Fieldset legend="Which kinds of accounts do you invest through?" description="Optional. Categories only — never enter account numbers.">
          <CheckboxCards
            name="account_types"
            options={ACCOUNT_TYPES}
            labels={LABELS.account_types}
            value={draft.account_types}
            onChange={(v) => set("account_types", v)}
            columns={3}
          />
        </Fieldset>
      </div>
    ),
    preferences: (
      <div className="space-y-8">
        <div className="grid gap-8 sm:grid-cols-2">
          <Fieldset legend="Brief length">
            <RadioCards name="brief_length" options={BRIEF_LENGTHS} labels={LABELS.brief_length} value={draft.brief_length} onChange={(v) => set("brief_length", v)} />
          </Fieldset>
          <Fieldset legend="Tone">
            <RadioCards name="tone" options={TONES} labels={LABELS.tone} value={draft.tone} onChange={(v) => set("tone", v)} />
          </Fieldset>
        </div>
        <Fieldset legend="Topics you'd like more on" description="Optional.">
          <CheckboxCards
            name="interests"
            options={INTERESTS}
            labels={LABELS.interests}
            value={draft.interests}
            onChange={(v) => set("interests", v)}
            columns={3}
          />
        </Fieldset>
        <Field label="Anything to skip?" htmlFor="exclusions" hint="Optional, e.g. crypto, political news.">
          <Textarea
            id="exclusions"
            rows={2}
            maxLength={500}
            value={draft.exclusions}
            onChange={(e) => set("exclusions", e.target.value)}
          />
        </Field>
        <Fieldset legend="Chat explanation style">
          <RadioCards name="chat_style" options={CHAT_STYLES} labels={LABELS.chat_style} value={draft.chat_style} onChange={(v) => set("chat_style", v)} columns={3} />
        </Fieldset>
        <Fieldset legend="Preferred chat focus">
          <RadioCards name="chat_focus" options={CHAT_FOCUSES} labels={LABELS.chat_focus} value={draft.chat_focus} onChange={(v) => set("chat_focus", v)} columns={2} />
        </Fieldset>
        <CheckboxRow
          label="Define financial terms when they come up"
          checked={draft.chat_glossary}
          onChange={(e) => set("chat_glossary", e.target.checked)}
        />
      </div>
    ),
    delivery: (
      <div className="space-y-8">
        <Fieldset
          legend="Also send me a short summary by"
          description="Your full brief is always on your dashboard. The summary links to it."
        >
          <RadioCards
            name="delivery_channel"
            options={DELIVERY_CHANNELS}
            labels={channelLabels}
            value={delivery.delivery_channel}
            onChange={changeChannel}
            disabledOptions={sms ? [] : ["sms", "both"]}
            columns={3}
          />
          {!sms ? (
            <p className="text-sm text-fg-3">
              We&apos;re finishing carrier registration for text messages. Email summaries are available now.
            </p>
          ) : null}
        </Fieldset>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field
            label="Summary time"
            htmlFor="delivery-time"
            hint={`${formatTime12h(earliestDeliveryTime(delivery.delivery_channel))}–${formatTime12h(latestDeliveryTime(delivery.delivery_channel))}, in your timezone. Sent on trading days (no weekends or market holidays).`}
          >
            <Select
              id="delivery-time"
              value={delivery.delivery_time}
              onChange={(e) => setDel("delivery_time", e.target.value)}
            >
              {deliveryTimeOptions(delivery.delivery_channel).map((t) => (
                <option key={t} value={t}>
                  {formatTime12h(t)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Timezone" htmlFor="timezone">
            <Select id="timezone" value={timezone} onChange={(e) => setDel("timezone", e.target.value)}>
              {timezoneOptions.map((tz) => (
                <option key={tz} value={tz}>
                  {tz.replace(/_/g, " ")}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        {/* Weekend recap is hidden in the MVP (PRD D6); the stored value is passed through unchanged. */}

        {sms && usesSms(delivery.delivery_channel) ? (
          <div className="space-y-4 rounded-xl border border-line bg-raised p-4">
            <Field
              label="Mobile number"
              htmlFor="phone"
              hint={phoneE164 ? `We'll text ${phoneE164}.` : "US numbers can be entered as (415) 555-0123."}
            >
              <Input
                id="phone"
                type="tel"
                autoComplete="tel"
                placeholder="(415) 555-0123"
                value={delivery.phone}
                onChange={(e) => setDel("phone", e.target.value)}
              />
            </Field>
            <p className="text-xs text-fg-3">
              Phone verification is coming soon. Until your number is verified, we&apos;ll keep sending your summary by
              email and won&apos;t send texts.
            </p>
            {needsSmsConsent ? (
              <>
                {numberOptedOut ? <Alert tone="warning">{SMS_NUMBER_OPTED_OUT_TEXT}</Alert> : null}
                <CheckboxRow
                  name="sms_consent"
                  label={SMS_CONSENT_TEXT}
                  checked={smsConsent}
                  onChange={(e) => setSmsConsent(e.target.checked)}
                />
              </>
            ) : (
              <p className="text-xs text-fg-3">You&apos;ve already agreed to receive texts at this number.</p>
            )}
          </div>
        ) : null}
      </div>
    ),
  };

  if (mode === "settings") {
    return (
      <div className="space-y-6">
        {steps.map((step) => (
          <Card key={step.id}>
            <h3 className="mb-6 text-base font-semibold text-fg">{step.title}</h3>
            {sections[step.id]}
          </Card>
        ))}
        <div className="sticky bottom-4 flex items-center justify-end gap-4 rounded-2xl border border-line bg-card/95 p-3 shadow-sm backdrop-blur">
          {error ? <p className="text-sm text-danger" role="alert">{error}</p> : null}
          {saved ? <p className="text-sm text-link" role="status">Saved.</p> : null}
          <Button onClick={submit} disabled={pending}>
            {pending ? "Saving…" : "Save preferences"}
          </Button>
        </div>
      </div>
    );
  }

  const step = steps[stepIndex];
  const isLast = stepIndex === steps.length - 1;
  return (
    <Card>
      <p className="mb-1 text-xs font-medium uppercase tracking-wide text-fg-3">
        Step {stepIndex + 1} of {steps.length}
      </p>
      <h2 className="mb-6 text-xl font-semibold text-fg">{step.title}</h2>
      {sections[step.id]}
      {error ? (
        <Alert tone="error" className="mt-6">
          {error}
        </Alert>
      ) : null}
      <div className="mt-8 flex items-center justify-between">
        <Button variant="secondary" onClick={() => { setError(null); setStepIndex((i) => Math.max(0, i - 1)); }} disabled={stepIndex === 0 || pending}>
          Back
        </Button>
        {isLast ? (
          <Button onClick={submit} disabled={pending}>
            {pending ? "Saving…" : "Finish"}
          </Button>
        ) : (
          <Button onClick={next}>Next</Button>
        )}
      </div>
    </Card>
  );
}
