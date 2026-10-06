// Password-reset copy and paths (Story 2.1 AC2). Kept out of the "use server" actions file, which may only export
// async functions.

/** Same words whether or not an account exists, so the form never reveals who has signed up. */
export const RESET_SENT =
  "If an account exists for that address, we've sent a link to set a new password. The link works once and expires soon.";

/** Where the reset email's link lands after /auth/confirm signs the reader in, and where Settings links to. */
export const RESET_PASSWORD_PATH = "/account/reset-password";

/** Where people go after saving a new password; the dashboard shows "Your password has been updated." */
export const PASSWORD_UPDATED_PATH = "/dashboard?password=updated";

/** The `redirectTo` for resetPasswordForEmail: /auth/confirm verifies the link, then opens the set-password page. */
export function resetRedirectUrl(appBaseUrl: string): string {
  return `${appBaseUrl.replace(/\/$/, "")}/auth/confirm?next=${RESET_PASSWORD_PATH}`;
}

/** Which email link failed at /auth/confirm, so the login page can say what to do next. */
export type LinkErrorKind = "reset" | "signup" | "other";

/** A reset link is single-use; a signup link that fails was usually clicked twice, so the account is confirmed. */
export function linkErrorKind(type: string | null, next: string): LinkErrorKind {
  if (type === "recovery" || next === RESET_PASSWORD_PATH) return "reset";
  if (type === "signup" || type === "email") return "signup";
  return "other";
}

export const LINK_ERROR_MESSAGES: Record<LinkErrorKind, string> = {
  reset: "That password reset link has already been used or has expired. Reset links work only once.",
  signup: "That confirmation link has already been used or has expired. If you've already confirmed, just log in.",
  other: "That link has already been used or has expired.",
};

export function parseLinkErrorKind(value: unknown): LinkErrorKind {
  return value === "reset" || value === "signup" ? value : "other";
}
