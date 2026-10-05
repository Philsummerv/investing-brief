import type { Metadata } from "next";
import Link from "next/link";
import { LoginForm } from "@/app/(auth)/auth-forms";
import { Card } from "@/components/ui";
import { LINK_ERROR_MESSAGES, parseLinkErrorKind } from "@/lib/auth-copy";

export const metadata: Metadata = { title: "Log in" };

export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  const { next, error, link } = await searchParams;
  const linkKind = parseLinkErrorKind(link);
  return (
    <div className="mx-auto max-w-sm pt-4 sm:pt-10">
      <h1 className="mb-6 text-center text-[28px] font-bold tracking-[-0.02em] text-fg">Log in</h1>
      <Card>
        {error === "confirm" ? (
          <p className="mb-4 text-sm text-danger">
            {LINK_ERROR_MESSAGES[linkKind]}{" "}
            {linkKind === "signup" ? (
              "Log in below."
            ) : (
              <Link href="/forgot-password" className="font-medium underline underline-offset-2">
                {linkKind === "reset" ? "Get a new reset link" : "Need a new password reset link?"}
              </Link>
            )}
          </p>
        ) : null}
        <LoginForm next={typeof next === "string" ? next : undefined} />
      </Card>
    </div>
  );
}
