// Product feature flags (docs/CONTRACTS.md#personalization-mode).
// NEXT_PUBLIC_* values are inlined at build time, so each must be referenced literally.

export const PERSONALIZATION_MODES = ["format_only", "goal_aware"] as const;
export type PersonalizationMode = (typeof PERSONALIZATION_MODES)[number];

/** Unknown or missing values fall back to the cautious default. */
export function parsePersonalizationMode(value: string | undefined): PersonalizationMode {
  return value === "goal_aware" ? "goal_aware" : "format_only";
}

/** Only "true" (case-insensitive) enables a boolean flag; anything else is off. */
export function parseBooleanFlag(value: string | undefined): boolean {
  return value?.trim().toLowerCase() === "true";
}

export function personalizationMode(): PersonalizationMode {
  return parsePersonalizationMode(process.env.NEXT_PUBLIC_PERSONALIZATION_MODE);
}

export function smsEnabled(): boolean {
  return parseBooleanFlag(process.env.NEXT_PUBLIC_SMS_ENABLED);
}

/**
 * PRD FR44 (founder decision 2026-10-01): while false, the Market commentary section shows "This part of the brief
 * is coming soon." for every reader, admins included. Server-only env (no NEXT_PUBLIC_ mirror).
 */
export function commentaryEnabled(): boolean {
  return parseBooleanFlag(process.env.COMMENTARY_SECTION_ENABLED);
}
