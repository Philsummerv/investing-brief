import type { Metadata } from "next";
import Link from "next/link";
import { SignupForm } from "@/app/(auth)/auth-forms";
import { Alert, Card } from "@/components/ui";
import { INVITE_MESSAGES, normalizeInviteToken } from "@/lib/invites";

export const metadata: Metadata = { title: "Sign up" };

export default async function SignupPage({ searchParams }: PageProps<"/signup">) {
  const { invite } = await searchParams;
  const token = normalizeInviteToken(invite);

  return (
    <div className="mx-auto max-w-md">
      <h1 className="text-center text-2xl font-semibold tracking-tight">Create your account</h1>
      <p className="mb-6 mt-2 text-center text-sm text-stone-600">
        Investing Brief is in a small private beta. You&apos;ll need an invite link to sign up.
      </p>
      <Card>
        {token ? (
          <SignupForm invite={token} />
        ) : (
          <div className="space-y-4">
            <Alert tone="info">
              {typeof invite === "string" && invite ? INVITE_MESSAGES.not_found : INVITE_MESSAGES.missing}
            </Alert>
            <p className="text-sm text-stone-600">
              Already have an account?{" "}
              <Link href="/login" className="font-medium text-emerald-800 underline underline-offset-2">
                Log in
              </Link>
            </p>
          </div>
        )}
      </Card>
    </div>
  );
}
