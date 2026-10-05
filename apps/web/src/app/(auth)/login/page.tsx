import type { Metadata } from "next";
import Link from "next/link";
import { LoginForm } from "@/app/(auth)/auth-forms";
import { Card } from "@/components/ui";

export const metadata: Metadata = { title: "Log in" };

export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  const { next, error } = await searchParams;
  return (
    <div className="mx-auto max-w-sm pt-4 sm:pt-10">
      <h1 className="mb-6 text-center text-[28px] font-bold tracking-[-0.02em] text-fg">Log in</h1>
      <Card>
        {error === "confirm" ? (
          <p className="mb-4 text-sm text-danger">
            That link is invalid or has expired. If it was a password reset link,{" "}
            <Link href="/forgot-password" className="font-medium underline underline-offset-2">
              request a new one
            </Link>
            .
          </p>
        ) : null}
        <LoginForm next={typeof next === "string" ? next : undefined} />
      </Card>
    </div>
  );
}
