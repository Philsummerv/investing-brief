import type { Metadata } from "next";
import { LoginForm } from "@/app/(auth)/auth-forms";
import { Card } from "@/components/ui";

export const metadata: Metadata = { title: "Log in" };

export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  const { next, error } = await searchParams;
  return (
    <div className="mx-auto max-w-sm">
      <h1 className="mb-6 text-center text-2xl font-semibold tracking-tight">Log in</h1>
      <Card>
        {error === "confirm" ? (
          <p className="mb-4 text-sm text-red-700">That confirmation link is invalid or has expired.</p>
        ) : null}
        <LoginForm next={typeof next === "string" ? next : undefined} />
      </Card>
    </div>
  );
}
