import type { Metadata } from "next";
import { SetPasswordForm } from "@/app/(auth)/auth-forms";
import { Card } from "@/components/ui";
import { requireUser } from "@/lib/supabase/server";

export const metadata: Metadata = { title: "Set a new password" };

/**
 * Story 2.1 AC2: reached from the password-reset email (via /auth/confirm, which signs the reader in with the
 * recovery link) or from Settings → Change password. Without a session the proxy and requireUser send people to log
 * in first.
 */
export default async function ResetPasswordPage() {
  const { user } = await requireUser("/account/reset-password");
  return (
    <div className="mx-auto max-w-sm pt-4 sm:pt-10">
      <h1 className="mb-2 text-center text-[28px] font-bold tracking-[-0.02em] text-fg">Set a new password</h1>
      {user.email ? (
        <p className="mb-6 text-center text-sm text-fg-3">
          For <span className="font-medium text-fg-2">{user.email}</span>
        </p>
      ) : null}
      <Card>
        <SetPasswordForm />
      </Card>
    </div>
  );
}
