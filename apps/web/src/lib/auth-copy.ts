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
