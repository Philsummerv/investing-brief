import type { Metadata } from "next";
import { cookies } from "next/headers";
import Link from "next/link";
import { SetPasswordForm } from "@/app/(auth)/auth-forms";
import { Card } from "@/components/ui";
import { RECOVERY_COOKIE, isRecoverySession } from "@/lib/recovery";
import { requireUser } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Set a new password" };

/**
 * Story 2.1 AC2. From the password-reset email (via /auth/confirm, which signs the reader in and marks the session as
 * a recovery session) it asks only for the new password. From Settings → Change password it also asks for the current
 * one (QA L1). The server action re-checks which case applies; this page only decides what to show.
 */
export default async function ResetPasswordPage() {
  const { supabase, user } = await requireUser("/account/reset-password");
  const [{ data }, cookieStore] = await Promise.all([supabase.auth.getClaims(), cookies()]);
  const recovery = isRecoverySession(data?.claims, cookieStore.get(RECOVERY_COOKIE)?.value, Math.floor(Date.now() / 1000));
  return (
    <div className="mx-auto max-w-sm pt-4 sm:pt-10">
      <h1 className="mb-2 text-center text-[28px] font-bold tracking-[-0.02em] text-fg">
        {recovery ? "Set a new password" : "Change password"}
      </h1>
      {user.email ? (
        <p className="mb-6 text-center text-sm text-fg-3">
          For <span className="font-medium text-fg-2">{user.email}</span>
        </p>
      ) : null}
      <Card>
        <SetPasswordForm needsCurrent={!recovery} />
        {!recovery ? (
          <p className="mt-4 text-center text-sm text-fg-3">
            Don&apos;t know your current password?{" "}
            <Link href="/forgot-password" className="font-medium text-link underline underline-offset-2 hover:text-link-hover">
              Reset it by email
            </Link>
          </p>
        ) : null}
      </Card>
    </div>
  );
}
