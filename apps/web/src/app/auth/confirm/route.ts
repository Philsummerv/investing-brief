import type { EmailOtpType, Session } from "@supabase/supabase-js";
import { NextResponse, type NextRequest } from "next/server";
import { RESET_PASSWORD_PATH, linkErrorKind } from "@/lib/auth-copy";
import { RECOVERY_COOKIE, RECOVERY_WINDOW_SECONDS, recoverySecret, recoveryToken, sessionIdFromAccessToken } from "@/lib/recovery";
import { createClient } from "@/lib/supabase/server";
import { safeNextPath } from "@/lib/request";

/** Email confirmation link target. Supports both token_hash (OTP) and PKCE `code` links. */
export async function GET(request: NextRequest) {
  const { searchParams } = request.nextUrl;
  const next = safeNextPath(searchParams.get("next"), "/onboarding/holdings");
  const tokenHash = searchParams.get("token_hash");
  const type = searchParams.get("type") as EmailOtpType | null;
  const code = searchParams.get("code");

  const supabase = await createClient();
  let session: Session | null = null;
  let ok = false;
  if (tokenHash && type) {
    const { data, error } = await supabase.auth.verifyOtp({ type, token_hash: tokenHash });
    ok = !error;
    session = data?.session ?? null;
  } else if (code) {
    const { data, error } = await supabase.auth.exchangeCodeForSession(code);
    ok = !error;
    session = data?.session ?? null;
  }

  // A failed link says which kind it was, so the login page can offer the right next step (a new reset link, or log in).
  const failed = `/login?error=confirm&link=${linkErrorKind(type, next)}`;
  const response = NextResponse.redirect(new URL(ok ? next : failed, request.url));
  // A verified password-reset link: mark this session (and only this one) as allowed to set a new password without
  // the current one, for 30 minutes (QA L1; lib/recovery.ts).
  const isRecovery = type === "recovery" || (Boolean(code) && next === RESET_PASSWORD_PATH);
  const sessionId = sessionIdFromAccessToken(session?.access_token);
  const key = recoverySecret();
  if (ok && isRecovery && sessionId && key) {
    response.cookies.set(RECOVERY_COOKIE, recoveryToken(sessionId, Math.floor(Date.now() / 1000), key), {
      httpOnly: true,
      secure: process.env.NODE_ENV === "production",
      sameSite: "lax",
      path: "/account",
      maxAge: RECOVERY_WINDOW_SECONDS,
    });
  }
  return response;
}
