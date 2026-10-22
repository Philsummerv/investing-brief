import type { Metadata } from "next";
import Link from "next/link";
import { SignupForm } from "@/app/(auth)/auth-forms";
import { Alert, Button, Card, Field, Input } from "@/components/ui";
import { INVITE_MESSAGES, inviteTokenFromInput } from "@/lib/invites";

export const metadata: Metadata = { title: "Sign up" };

export default async function SignupPage({ searchParams }: PageProps<"/signup">) {
  const { invite } = await searchParams;
  const token = inviteTokenFromInput(invite);

  return (
    <div className="mx-auto max-w-md pt-4 sm:pt-10">
      <h1 className="text-center text-[28px] font-bold tracking-[-0.02em] text-fg">Create your account</h1>
      <p className="mb-6 mt-2 text-center text-sm text-fg-3">
        investingbrief.ai is in a small private beta. You&apos;ll need an invite link to sign up.
      </p>
      <Card>
        {token ? (
          <SignupForm invite={token} />
        ) : (
          <div className="space-y-4">
            <Alert tone="info">
              {typeof invite === "string" && invite ? INVITE_MESSAGES.not_found : INVITE_MESSAGES.missing}
            </Alert>
            {/* A plain GET form, so it works even before the page's JavaScript loads. */}
            <form action="/signup" method="get" className="space-y-4">
              <Field
                label="Invite code"
                htmlFor="invite"
                hint="Paste the code from your invite email, or the whole invite link."
              >
                <Input
                  id="invite"
                  name="invite"
                  autoComplete="off"
                  autoCapitalize="none"
                  spellCheck={false}
                  required
                />
              </Field>
              <Button type="submit" className="w-full">
                Continue
              </Button>
            </form>
            <p className="text-sm text-fg-3">
              Already have an account?{" "}
              <Link href="/login" className="font-medium text-link underline underline-offset-2 hover:text-link-hover">
                Log in
              </Link>
            </p>
          </div>
        )}
      </Card>
    </div>
  );
}
