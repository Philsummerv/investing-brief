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

/** Server-only `ADMIN_EMAILS`: comma-separated, any case. */
export function isAdminEmail(email: string | null | undefined, list: string | undefined = process.env.ADMIN_EMAILS): boolean {
  const wanted = email?.trim().toLowerCase();
  if (!wanted) return false;
  return (list ?? "")
    .split(",")
    .map((e) => e.trim().toLowerCase())
    .some((e) => e === wanted);
}

/**
 * Story 8.2 (PRD F30, QA S2): who may open a filing change summary. The same switches as the research service:
 * FILING_CHANGES_ENABLED for everyone; with only FILING_CHANGES_FOUNDER_PREVIEW, readers whose email is in
 * ADMIN_EMAILS. Both off: nobody. Server-only env (no NEXT_PUBLIC_ mirror); the table itself is service-role only.
 */
export function filingChangesVisibleTo(email: string | null | undefined): boolean {
  if (parseBooleanFlag(process.env.FILING_CHANGES_ENABLED)) return true;
  return parseBooleanFlag(process.env.FILING_CHANGES_FOUNDER_PREVIEW) && isAdminEmail(email);
}

/**
 * Story 11.2 (PRD F30): who sees "learn as you read" term explanations on the brief page. GLOSSARY_ENABLED for
 * everyone, but only once the founder has approved the glossary version (`founderApproved`, from glossary-data.json;
 * QA M1); GLOSSARY_FOUNDER_PREVIEW for readers whose email is in ADMIN_EMAILS, approved or not, so the founder can
 * review pending text. Both off: the brief page renders exactly as before. Web only; server-only env.
 */
export function glossaryVisibleTo(email: string | null | undefined, founderApproved: boolean): boolean {
  if (founderApproved && parseBooleanFlag(process.env.GLOSSARY_ENABLED)) return true;
  return parseBooleanFlag(process.env.GLOSSARY_FOUNDER_PREVIEW) && isAdminEmail(email);
}
