"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { z } from "zod";
import {
  DISCLAIMER_LONG,
  DISCLAIMER_VERSION,
  EMAIL_SIGNUP_CONSENT_TEXT,
  TERMS_CONSENT_TEXT,
  TERMS_VERSION,
} from "@/lib/constants";
import {
  hashInviteToken,
  INVITE_MESSAGES,
  inviteProblem,
  normalizeInviteToken,
  parseBetaMaxUsers,
  type InviteProblem,
} from "@/lib/invites";
import { PASSWORD_UPDATED_PATH, RESET_PASSWORD_PATH, RESET_SENT, resetRedirectUrl } from "@/lib/auth-copy";
import { RECOVERY_COOKIE, isRecoverySession } from "@/lib/recovery";
import { requestMeta, safeNextPath } from "@/lib/request";
import { createAdminClient } from "@/lib/supabase/admin";
import { createClient } from "@/lib/supabase/server";

type FieldErrors = Partial<Record<"email" | "password" | "current" | "confirm" | "terms" | "disclaimer", string>>;

export type AuthState =
  | {
      error?: string;
      fieldErrors?: FieldErrors;
      message?: string;
      email?: string;
    }
  | undefined;

const credentials = z.object({
  email: z.email("Enter a valid email address").trim().toLowerCase(),
  password: z.string().min(8, "Password must be at least 8 characters").max(72),
});

const CHECK_EMAIL = "Check your email to confirm your account, then log in.";
const PASSWORD_RULE = z.string().min(8, "Password must be at least 8 characters").max(72, "Password must be at most 72 characters");

const NOT_SAVED = "We couldn't finish creating your account. Nothing was saved. Try again.";

export async function login(_prev: AuthState, formData: FormData): Promise<AuthState> {
  const parsed = credentials.safeParse({
    email: formData.get("email"),
    password: formData.get("password"),
  });
  const email = String(formData.get("email") ?? "");
  if (!parsed.success) return { error: parsed.error.issues[0].message, email };

  const supabase = await createClient();
  const { error } = await supabase.auth.signInWithPassword(parsed.data);
  if (error) return { error: "Incorrect email or password.", email };

  redirect(safeNextPath(formData.get("next")));
}

/** Friendly pre-check of the invite and beta capacity (the auth.users trigger is the real gate). */
async function checkInvite(
  admin: ReturnType<typeof createAdminClient>,
  token: string | null,
  email: string,
): Promise<InviteProblem | null> {
  if (!token) return "missing";

  const { data: invite, error } = await admin
    .from("invites")
    .select("email,expires_at,accepted_at,revoked_at")
    .eq("token_hash", hashInviteToken(token))
    .maybeSingle();
  if (error) throw error;
  const problem = inviteProblem(invite, email);
  if (problem) return problem;

  const { count, error: countError } = await admin.from("profiles").select("user_id", { count: "exact", head: true });
  if (countError) throw countError;
  if ((count ?? 0) >= parseBetaMaxUsers(process.env.BETA_MAX_USERS)) return "beta_full";
  return null;
}

export async function signup(_prev: AuthState, formData: FormData): Promise<AuthState> {
  const email = String(formData.get("email") ?? "");
  const token = normalizeInviteToken(formData.get("invite"));

  const fieldErrors: FieldErrors = {};
  const parsed = credentials.safeParse({ email, password: formData.get("password") });
  if (!parsed.success) {
    for (const issue of parsed.error.issues) {
      const key = issue.path[0] as "email" | "password";
      fieldErrors[key] ??= issue.message;
    }
  }
  if (formData.get("terms") !== "on") {
    fieldErrors.terms = "Check the box to agree to the Terms of Service and Privacy Policy.";
  }
  if (formData.get("disclaimer") !== "on") {
    fieldErrors.disclaimer = "Check the box to confirm you've read the Disclaimer.";
  }
  if (!parsed.success || Object.keys(fieldErrors).length > 0) {
    const n = Object.keys(fieldErrors).length;
    return { error: `Fix ${n} problem${n === 1 ? "" : "s"} to continue.`, fieldErrors, email };
  }

  let admin: ReturnType<typeof createAdminClient>;
  try {
    admin = createAdminClient();
    const problem = await checkInvite(admin, token, parsed.data.email);
    if (problem) return { error: INVITE_MESSAGES[problem], email };
  } catch (err) {
    console.error("signup: invite check failed", err);
    return { error: NOT_SAVED, email };
  }

  const supabase = await createClient();
  const appUrl = (process.env.APP_BASE_URL ?? "http://localhost:3000").replace(/\/$/, "");
  const { data, error } = await supabase.auth.signUp({
    ...parsed.data,
    options: {
      emailRedirectTo: `${appUrl}/auth/confirm?next=/onboarding/holdings`,
      // Checked and consumed by the `require_invite` trigger on auth.users.
      data: { invite_token: token },
    },
  });
  if (error || !data.user) {
    // The trigger rejects the insert if the invite was claimed between our check and the signup.
    console.error("signup: auth.signUp failed", error);
    const inviteRace = /invite|database error/i.test(error?.message ?? "");
    return { error: inviteRace ? INVITE_MESSAGES.used : NOT_SAVED, email };
  }
  // With email confirmation on, an existing address returns an obfuscated user with no identities and
  // nothing is inserted (the invite stays open). Don't reveal whether the account exists.
  if (!data.session && data.user.identities?.length === 0) {
    return { message: CHECK_EMAIL, email };
  }

  // Record the clickwrap and email consent with the service role (there may be no session yet).
  const meta = await requestMeta();
  const userId = data.user.id;
  const { error: consentError } = await admin.from("consents").insert([
    { user_id: userId, type: "terms", consent_text: TERMS_CONSENT_TEXT, version: TERMS_VERSION, ...meta },
    { user_id: userId, type: "disclaimer", consent_text: DISCLAIMER_LONG, version: DISCLAIMER_VERSION, ...meta },
    {
      user_id: userId,
      type: "email",
      consent_text: EMAIL_SIGNUP_CONSENT_TEXT,
      version: TERMS_VERSION,
      channel_address: parsed.data.email,
      ...meta,
    },
  ]);
  if (consentError) {
    // Never leave an account without its consent records: reopen the invite, then delete the user.
    console.error("signup: failed to record consents; rolling back", consentError);
    await admin
      .from("invites")
      .update({ accepted_at: null, accepted_user_id: null })
      .eq("accepted_user_id", userId);
    const { error: deleteError } = await admin.auth.admin.deleteUser(userId);
    if (deleteError) console.error("signup: rollback deleteUser failed", deleteError);
    if (data.session) await supabase.auth.signOut();
    return { error: NOT_SAVED, email };
  }

  if (!data.session) return { message: CHECK_EMAIL, email };
  redirect("/onboarding/holdings");
}

function appBaseUrl(): string {
  return (process.env.APP_BASE_URL ?? "http://localhost:3000").replace(/\/$/, "");
}

/** "Forgot password?": always answers with RESET_SENT (never reveals whether the address has an account). */
export async function requestPasswordReset(_prev: AuthState, formData: FormData): Promise<AuthState> {
  const parsed = z.email("Enter a valid email address").trim().toLowerCase().safeParse(formData.get("email"));
  const email = String(formData.get("email") ?? "");
  if (!parsed.success) return { error: parsed.error.issues[0].message, email };

  const supabase = await createClient();
  const { error } = await supabase.auth.resetPasswordForEmail(parsed.data, {
    redirectTo: resetRedirectUrl(appBaseUrl()),
  });
  // Rate limits and unknown addresses get the same answer; the reason only goes to the server log.
  if (error) console.error("requestPasswordReset: resetPasswordForEmail failed", error.message);
  return { message: RESET_SENT, email: parsed.data };
}

/** "Set a new password", from the recovery link's session or from Settings → Change password. */
export async function updatePassword(_prev: AuthState, formData: FormData): Promise<AuthState> {
  const parsed = PASSWORD_RULE.safeParse(formData.get("password"));
  if (!parsed.success) return { fieldErrors: { password: parsed.error.issues[0].message }, error: "Fix 1 problem to continue." };
  if (formData.get("confirm") !== parsed.data) {
    return { fieldErrors: { confirm: "The two passwords don't match." }, error: "Fix 1 problem to continue." };
  }

  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();
  if (!user) redirect(`/login?next=${encodeURIComponent(RESET_PASSWORD_PATH)}`);

  // QA L1: only a session from a password-reset link may skip the current password (lib/recovery.ts).
  const cookieStore = await cookies();
  const { data: claimData } = await supabase.auth.getClaims();
  const recovery = isRecoverySession(
    claimData?.claims,
    cookieStore.get(RECOVERY_COOKIE)?.value,
    Math.floor(Date.now() / 1000),
  );
  if (!recovery) {
    const current = String(formData.get("current") ?? "");
    if (!current) return { fieldErrors: { current: "Enter your current password." }, error: "Fix 1 problem to continue." };
    if (!user.email) return { error: "We couldn't check your current password. Use \"Forgot password?\" instead." };
    const { error: checkError } = await supabase.auth.signInWithPassword({ email: user.email, password: current });
    if (checkError) {
      return { fieldErrors: { current: "That isn't your current password." }, error: "Fix 1 problem to continue." };
    }
  }

  const { error } = await supabase.auth.updateUser({ password: parsed.data });
  if (error) {
    console.error("updatePassword: updateUser failed", error.message);
    const same = /different from the old|same password/i.test(error.message);
    return {
      error: same ? "Choose a password you haven't used for this account." : "We couldn't save your new password. Try again.",
    };
  }
  // QA L2: a changed password ends every other session (other browsers and devices stay signed out).
  const { error: signOutError } = await supabase.auth.signOut({ scope: "others" });
  if (signOutError) console.error("updatePassword: signOut(others) failed", signOutError.message);
  cookieStore.delete({ name: RECOVERY_COOKIE, path: "/account" });
  redirect(PASSWORD_UPDATED_PATH);
}

export async function signOut() {
  const supabase = await createClient();
  await supabase.auth.signOut();
  redirect("/");
}
