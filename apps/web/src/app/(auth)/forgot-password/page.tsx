import type { Metadata } from "next";
import { ForgotPasswordForm } from "@/app/(auth)/auth-forms";
import { Card } from "@/components/ui";

export const metadata: Metadata = { title: "Reset your password" };

export default function ForgotPasswordPage() {
  return (
    <div className="mx-auto max-w-sm pt-4 sm:pt-10">
      <h1 className="mb-2 text-center text-[28px] font-bold tracking-[-0.02em] text-fg">Reset your password</h1>
      <p className="mb-6 text-center text-sm text-fg-3">
        Enter the email you use for your account. We&apos;ll send a link to set a new password.
      </p>
      <Card>
        <ForgotPasswordForm />
      </Card>
    </div>
  );
}
