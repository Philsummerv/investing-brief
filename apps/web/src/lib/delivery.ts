import { z } from "zod";
import { isValidTimezone } from "@/lib/dates";

export const DELIVERY_CHANNELS = ["email", "sms", "both"] as const;
export type Channel = (typeof DELIVERY_CHANNELS)[number];

export const CHANNEL_LABELS: Record<Channel, string> = {
  email: "Email",
  sms: "Text message (SMS)",
  both: "Email and SMS",
};

export const US_TIMEZONES = [
  "America/New_York",
  "America/Chicago",
  "America/Denver",
  "America/Phoenix",
  "America/Los_Angeles",
  "America/Anchorage",
  "Pacific/Honolulu",
] as const;

export const E164_RE = /^\+[1-9]\d{7,14}$/;

/** Normalize user input to E.164. Bare 10-digit numbers are assumed to be US (+1). */
export function normalizePhone(input: string): string | null {
  const trimmed = input.trim();
  if (!trimmed) return null;
  const digits = trimmed.replace(/\D/g, "");
  let candidate: string;
  if (trimmed.startsWith("+")) candidate = `+${digits}`;
  else if (digits.length === 10) candidate = `+1${digits}`;
  else if (digits.length === 11 && digits.startsWith("1")) candidate = `+${digits}`;
  else return null;
  return E164_RE.test(candidate) ? candidate : null;
}

export const usesSms = (channel: Channel) => channel === "sms" || channel === "both";
export const usesEmail = (channel: Channel) => channel === "email" || channel === "both";

/** The deliverer runs every 15 minutes, so times are restricted to quarter hours. */
export const DELIVERY_TIME_RE = /^([01]\d|2[0-3]):(00|15|30|45)$/;

// Delivery window (CONTRACTS "Delivery times", PRD D8): briefs are ready around 06:50 ET, so email runs
// 07:00–21:00 local. SMS runs 08:00–20:45 local: TCPA quiet hours, with a 15-minute margin before 9pm
// (PO decision F7).
export const EMAIL_EARLIEST_TIME = "07:00";
export const EMAIL_LATEST_TIME = "21:00";
export const SMS_EARLIEST_TIME = "08:00";
export const SMS_LATEST_TIME = "20:45";

export function earliestDeliveryTime(channel: Channel): string {
  return usesSms(channel) ? SMS_EARLIEST_TIME : EMAIL_EARLIEST_TIME;
}

export function latestDeliveryTime(channel: Channel): string {
  return usesSms(channel) ? SMS_LATEST_TIME : EMAIL_LATEST_TIME;
}

/** Default send time is the earliest allowed: 07:00 for email, 08:00 once SMS is involved. */
export function defaultDeliveryTime(channel: Channel): string {
  return earliestDeliveryTime(channel);
}

export function isAllowedDeliveryTime(channel: Channel, hhmm: string): boolean {
  if (!DELIVERY_TIME_RE.test(hhmm)) return false;
  return hhmm >= earliestDeliveryTime(channel) && hhmm <= latestDeliveryTime(channel);
}

export function deliveryTimeOptions(channel: Channel = "email"): string[] {
  const out: string[] = [];
  for (let h = 0; h <= 23; h++) {
    for (const m of ["00", "15", "30", "45"]) out.push(`${String(h).padStart(2, "0")}:${m}`);
  }
  return out.filter((t) => isAllowedDeliveryTime(channel, t));
}

/** Postgres `time` ("07:00:00") -> "07:00". */
export function toHHMM(time: string | null | undefined): string {
  const m = time?.match(/^(\d{2}):(\d{2})/);
  return m ? `${m[1]}:${m[2]}` : "07:00";
}

export function formatTime12h(hhmm: string): string {
  const [h, m] = hhmm.split(":").map(Number);
  const suffix = h >= 12 ? "PM" : "AM";
  const hour = h % 12 === 0 ? 12 : h % 12;
  return `${hour}:${String(m).padStart(2, "0")} ${suffix}`;
}

export const deliverySchema = z
  .strictObject({
    delivery_channel: z.enum(DELIVERY_CHANNELS),
    delivery_time: z.string().regex(DELIVERY_TIME_RE, "Pick a delivery time"),
    timezone: z.string().refine(isValidTimezone, "Unknown timezone"),
    weekend_recap: z.boolean(),
    phone_e164: z.string().regex(E164_RE, "Enter a valid mobile number, e.g. +14155550123").nullable(),
    sms_consent: z.boolean(),
  })
  .superRefine((d, ctx) => {
    if (usesSms(d.delivery_channel) && !d.phone_e164) {
      ctx.addIssue({ code: "custom", path: ["phone_e164"], message: "A mobile number is required for SMS" });
    }
    if (DELIVERY_TIME_RE.test(d.delivery_time) && !isAllowedDeliveryTime(d.delivery_channel, d.delivery_time)) {
      ctx.addIssue({
        code: "custom",
        path: ["delivery_time"],
        message: `Pick a time between ${formatTime12h(earliestDeliveryTime(d.delivery_channel))} and ${formatTime12h(latestDeliveryTime(d.delivery_channel))}`,
      });
    }
  });

export type DeliveryPrefs = z.infer<typeof deliverySchema>;

export type CurrentSms = {
  delivery_channel: Channel;
  phone_e164: string | null;
  sms_opted_out: boolean;
  has_sms_consent: boolean;
  /**
   * `sms_number_opted_out(phone_e164)`: the saved number's latest SMS consent event, from any account or
   * none, is a STOP (CONTRACTS C14, SMS-001). Looked up server-side with the service role; omitted = false.
   */
  number_opted_out?: boolean;
};

/**
 * TCPA: a fresh SMS consent is needed when SMS is newly chosen, the number changed,
 * the user previously opted out, or the saved number was opted out by a STOP (from any account or none).
 * Shared by the form and the server action.
 */
export function smsConsentRequired(
  next: { delivery_channel: Channel; phone_e164: string | null },
  current: CurrentSms | null,
): boolean {
  if (!usesSms(next.delivery_channel)) return false;
  if (!current || !current.has_sms_consent) return true;
  if (!usesSms(current.delivery_channel)) return true;
  if (current.sms_opted_out) return true;
  if (current.phone_e164 !== next.phone_e164) return true;
  return current.number_opted_out === true;
}

/** Whether to show SMS_NUMBER_OPTED_OUT_TEXT: the number being saved is the saved one, reported opted out. */
export function showNumberOptedOutNotice(
  next: { delivery_channel: Channel; phone_e164: string | null },
  current: CurrentSms | null,
): boolean {
  return (
    usesSms(next.delivery_channel) &&
    current?.number_opted_out === true &&
    current.phone_e164 !== null &&
    current.phone_e164 === next.phone_e164
  );
}
