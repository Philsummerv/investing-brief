import "server-only";
import { createHmac, timingSafeEqual } from "node:crypto";

// Story 2.1 (QA L1): the "Set a new password" page skips the current-password check only for a session that came from
// a password-reset email. Two independent signals, either is enough:
//   1. a short-lived httpOnly cookie that /auth/confirm sets only after verifying a recovery link. It is HMAC-signed
//      and bound to that session's id, so it can't be forged or carried to another session, even by someone holding
//      the session itself;
//   2. Supabase's own "recovery" sign-in method in the verified access token (`amr`), when recent.
// Anything else (Settings → Change password) must enter the current password.

export const RECOVERY_COOKIE = "ib_pw_recovery";
export const RECOVERY_WINDOW_SECONDS = 30 * 60;

/**
 * Server secret for signing the cookie: PASSWORD_RECOVERY_SECRET, else UNSUBSCRIBE_SIGNING_SECRET so deploys keep
 * working until the dedicated one is added (domain-separated from the unsubscribe use by the message prefix).
 */
export function recoverySecret(): string | null {
  return process.env.PASSWORD_RECOVERY_SECRET || process.env.UNSUBSCRIBE_SIGNING_SECRET || null;
}

function sign(key: string, sessionId: string, exp: number): string {
  return createHmac("sha256", key).update(`pw-recovery:v1:${sessionId}:${exp}`).digest("hex");
}

export function recoveryToken(sessionId: string, nowSeconds: number, key: string): string {
  const exp = nowSeconds + RECOVERY_WINDOW_SECONDS;
  return `${exp}.${sign(key, sessionId, exp)}`;
}

export function verifyRecoveryToken(
  token: string | undefined,
  sessionId: string | undefined,
  nowSeconds: number,
  key: string | null,
): boolean {
  if (!token || !sessionId || !key) return false;
  const [expText, sig] = token.split(".");
  const exp = Number(expText);
  if (!Number.isInteger(exp) || exp < nowSeconds || exp > nowSeconds + RECOVERY_WINDOW_SECONDS || !sig) return false;
  const want = Buffer.from(sign(key, sessionId, exp), "hex");
  const got = Buffer.from(sig, "hex");
  return got.length === want.length && timingSafeEqual(got, want);
}

/** The `session_id` claim of a Supabase access token we were just given by Supabase (not user input). */
export function sessionIdFromAccessToken(accessToken: string | undefined): string | null {
  const payload = accessToken?.split(".")[1];
  if (!payload) return null;
  try {
    const claims = JSON.parse(Buffer.from(payload, "base64url").toString("utf8")) as { session_id?: unknown };
    return typeof claims.session_id === "string" ? claims.session_id : null;
  } catch {
    return null;
  }
}

type Claims = { session_id?: unknown; amr?: unknown } | null | undefined;

/** Supabase lists how the session signed in (`amr`); a recent "recovery" entry means a reset link. */
export function recentRecoveryAmr(claims: Claims, nowSeconds: number): boolean {
  const amr = Array.isArray(claims?.amr) ? claims.amr : [];
  return amr.some(
    (entry: { method?: unknown; timestamp?: unknown }) =>
      entry?.method === "recovery" &&
      typeof entry.timestamp === "number" &&
      nowSeconds - entry.timestamp <= RECOVERY_WINDOW_SECONDS,
  );
}

/** True when the current (verified) session came from a password-reset link in the last 30 minutes. */
export function isRecoverySession(claims: Claims, cookieValue: string | undefined, nowSeconds: number): boolean {
  if (recentRecoveryAmr(claims, nowSeconds)) return true;
  const sessionId = typeof claims?.session_id === "string" ? claims.session_id : undefined;
  return verifyRecoveryToken(cookieValue, sessionId, nowSeconds, recoverySecret());
}

/** `isRecoverySession` at the current time (keeps the clock out of React render code). */
export function isRecoverySessionNow(claims: Claims, cookieValue: string | undefined): boolean {
  return isRecoverySession(claims, cookieValue, Math.floor(Date.now() / 1000));
}
