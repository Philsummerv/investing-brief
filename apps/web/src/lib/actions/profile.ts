"use server";

import { revalidatePath } from "next/cache";
import {
  EMAIL_CONSENT_TEXT,
  EMAIL_STOP_CONFIRM_TEXT,
  SMS_CONSENT_TEXT,
  SMS_CONSENT_VERSION,
  SMS_NUMBER_OPTED_OUT_TEXT,
  SMS_OPT_OUT_TEXT,
  TERMS_VERSION,
} from "@/lib/constants";
import type { ConsentType, ProfileRow } from "@/lib/database.types";
import { hasSmsConsent, loadProfile } from "@/lib/data";
import { deliverySchema, smsConsentRequired, usesSms, type CurrentSms } from "@/lib/delivery";
import { personalizationMode, smsEnabled } from "@/lib/flags";
import { preserveStoredGoalFields, questionnaireSchemaFor } from "@/lib/questionnaire";
import { requestMeta } from "@/lib/request";
import { isSmsNumberOptedOut } from "@/lib/sms-opt-out";
import { createClient } from "@/lib/supabase/server";
import type { ActionResult } from "@/lib/actions/holdings";

async function authed() {
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();
  return { supabase, user };
}

const SESSION_EXPIRED = "Your session expired. Please log in again.";

/**
 * Appends a consent row. `channelAddress` is the E.164 phone (sms types) or lower-cased email
 * (email types) the consent covers (CONTRACTS C14).
 */
async function insertConsent(
  supabase: Awaited<ReturnType<typeof createClient>>,
  userId: string,
  type: ConsentType,
  text: string,
  version: string,
  channelAddress: string | null,
) {
  const meta = await requestMeta();
  return supabase
    .from("consents")
    .insert({ user_id: userId, type, consent_text: text, version, channel_address: channelAddress, ...meta });
}

export async function saveProfile(input: {
  questionnaire: unknown;
  delivery: unknown;
  completeOnboarding: boolean;
}): Promise<ActionResult> {
  const mode = personalizationMode();
  const q = questionnaireSchemaFor(mode).safeParse(input.questionnaire);
  if (!q.success) return { ok: false, error: `Questionnaire: ${q.error.issues[0].message}` };
  const d = deliverySchema.safeParse(input.delivery);
  if (!d.success) return { ok: false, error: d.error.issues[0].message };
  const delivery = d.data;
  if (!smsEnabled() && usesSms(delivery.delivery_channel)) {
    return { ok: false, error: "Text message delivery is coming soon. Please choose email for now." };
  }

  const { supabase, user } = await authed();
  if (!user) return { ok: false, error: SESSION_EXPIRED };

  const [profile, consented] = await Promise.all([loadProfile(supabase, user.id), hasSmsConsent(supabase, user.id)]);
  if (!profile) return { ok: false, error: "Profile not found. Please contact support." };

  if (input.completeOnboarding) {
    const { count } = await supabase
      .from("holdings")
      .select("id", { count: "exact", head: true })
      .eq("user_id", user.id);
    if (!count) return { ok: false, error: "Add at least one holding before finishing setup." };
  }

  const current: CurrentSms = {
    delivery_channel: profile.delivery_channel,
    phone_e164: profile.phone_e164,
    sms_opted_out: profile.sms_opted_out,
    has_sms_consent: consented,
  };
  let needsConsent = smsConsentRequired(delivery, current);
  // SMS-001: a STOP from this number (any account or none) needs a fresh consent even when nothing else
  // changed. Only asked when it could change the answer (SMS chosen, same number, nothing else requires
  // consent); SMS delivery is rejected above while SMS_ENABLED is off, so this never runs then.
  if (!needsConsent && usesSms(delivery.delivery_channel)) {
    current.number_opted_out = await isSmsNumberOptedOut(delivery.phone_e164);
    needsConsent = smsConsentRequired(delivery, current);
  }
  if (needsConsent && !delivery.sms_consent) {
    return {
      ok: false,
      error: current.number_opted_out
        ? SMS_NUMBER_OPTED_OUT_TEXT
        : "Please agree to receive text messages, or choose email delivery.",
    };
  }

  const update: Partial<ProfileRow> = {
    // format_only: keep any goal fields stored earlier (ignored downstream) instead of erasing them.
    questionnaire: mode === "format_only" ? preserveStoredGoalFields(q.data, profile.questionnaire) : q.data,
    delivery_channel: delivery.delivery_channel,
    delivery_time: delivery.delivery_time,
    timezone: delivery.timezone,
    weekend_recap: delivery.weekend_recap,
  };
  // The phone field is hidden while SMS is disabled; leave any stored number untouched.
  if (smsEnabled()) {
    update.phone_e164 = delivery.phone_e164;
    if (delivery.phone_e164 !== profile.phone_e164) update.phone_verified = false;
  }
  if (needsConsent) update.sms_opted_out = false;
  if (input.completeOnboarding) update.onboarding_done = true;

  // Record consent before changing the channel so there is never SMS delivery without a consent row.
  if (needsConsent) {
    const { error } = await insertConsent(
      supabase,
      user.id,
      "sms",
      SMS_CONSENT_TEXT,
      SMS_CONSENT_VERSION,
      delivery.phone_e164,
    );
    if (error) {
      console.error("saveProfile: sms consent insert failed", error);
      return { ok: false, error: "We couldn't record your SMS consent. Please try again." };
    }
  }

  const { error } = await supabase.from("profiles").update(update).eq("user_id", user.id);
  if (error) {
    if (error.code === "23505") return { ok: false, error: "That phone number is already used by another account." };
    console.error("saveProfile: update failed", error);
    return { ok: false, error: "Something went wrong saving your preferences. Please try again." };
  }

  revalidatePath("/dashboard");
  revalidatePath("/settings");
  return { ok: true, data: null };
}

/**
 * Settings email toggle. Stopping records the confirmation the user saw (EMAIL_STOP_CONFIRM_TEXT);
 * turning emails back on requires the checkbox labelled EMAIL_CONSENT_TEXT and records `email_resubscribe`.
 */
export async function setEmailSubscribed(subscribed: boolean, consent = false): Promise<ActionResult> {
  const { supabase, user } = await authed();
  if (!user) return { ok: false, error: SESSION_EXPIRED };
  const profile = await loadProfile(supabase, user.id);
  if (!profile) return { ok: false, error: "Profile not found." };
  if (profile.email_unsubscribed === !subscribed) return { ok: true, data: null };
  if (subscribed && !consent) return { ok: false, error: "Check the box to turn emails back on." };
  if (subscribed && profile.email_suppressed_at) {
    return { ok: false, error: "We couldn't deliver to this address, so emails can't be turned back on here." };
  }

  const address = (profile.email ?? user.email ?? "").toLowerCase() || null;
  const inserted = subscribed
    ? await insertConsent(supabase, user.id, "email_resubscribe", EMAIL_CONSENT_TEXT, TERMS_VERSION, address)
    : await insertConsent(supabase, user.id, "email_unsubscribe", EMAIL_STOP_CONFIRM_TEXT, TERMS_VERSION, address);
  if (inserted.error) {
    console.error("setEmailSubscribed: consent insert failed", inserted.error);
    return { ok: false, error: "Something went wrong. Please try again." };
  }
  const { error } = await supabase
    .from("profiles")
    .update({ email_unsubscribed: !subscribed })
    .eq("user_id", user.id);
  if (error) return { ok: false, error: "Something went wrong. Please try again." };

  revalidatePath("/settings");
  return { ok: true, data: null };
}

export async function setSmsSubscribed(subscribed: boolean, consent: boolean): Promise<ActionResult> {
  const { supabase, user } = await authed();
  if (!user) return { ok: false, error: SESSION_EXPIRED };
  const profile = await loadProfile(supabase, user.id);
  if (!profile) return { ok: false, error: "Profile not found." };
  if (profile.sms_opted_out === !subscribed) return { ok: true, data: null };

  if (subscribed) {
    if (!smsEnabled()) return { ok: false, error: "Text messages are coming soon." };
    if (!profile.phone_e164) return { ok: false, error: "Add a mobile number in delivery preferences first." };
    if (!consent) return { ok: false, error: "Please agree to receive text messages." };
  }

  const inserted = subscribed
    ? await insertConsent(supabase, user.id, "sms", SMS_CONSENT_TEXT, SMS_CONSENT_VERSION, profile.phone_e164)
    : await insertConsent(supabase, user.id, "sms_opt_out", SMS_OPT_OUT_TEXT, SMS_CONSENT_VERSION, profile.phone_e164);
  if (inserted.error) {
    console.error("setSmsSubscribed: consent insert failed", inserted.error);
    return { ok: false, error: "Something went wrong. Please try again." };
  }
  const { error } = await supabase.from("profiles").update({ sms_opted_out: !subscribed }).eq("user_id", user.id);
  if (error) return { ok: false, error: "Something went wrong. Please try again." };

  revalidatePath("/settings");
  return { ok: true, data: null };
}
