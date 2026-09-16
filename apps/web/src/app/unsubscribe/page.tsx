import type { Metadata } from "next";
import Link from "next/link";
import { Alert, Button, Card } from "@/components/ui";
import { EMAIL_UNSUBSCRIBE_TEXT } from "@/lib/constants";
import { maskEmail } from "@/lib/mask";
import { createAdminClient } from "@/lib/supabase/admin";
import { verifyUnsubscribeToken } from "@/lib/unsubscribe";

export const metadata: Metadata = { title: "Unsubscribe", robots: { index: false } };

type LinkState =
  | { kind: "invalid" }
  | { kind: "already" }
  | { kind: "confirm"; masked: string | null };

/**
 * Read-only look at the link (spec §3.6). This GET never writes: corporate mail scanners pre-fetch
 * links, so only the button's POST to /api/unsubscribe unsubscribes.
 */
async function inspect(token: string): Promise<LinkState> {
  let userId: string | null;
  try {
    userId = verifyUnsubscribeToken(token);
  } catch {
    return { kind: "confirm", masked: null }; // misconfigured: let the POST report the error
  }
  if (!userId) return { kind: "invalid" };
  try {
    const { data } = await createAdminClient()
      .from("profiles")
      .select("email,email_unsubscribed")
      .eq("user_id", userId)
      .maybeSingle();
    if (!data) return { kind: "invalid" };
    if (data.email_unsubscribed) return { kind: "already" };
    return { kind: "confirm", masked: maskEmail(data.email) };
  } catch {
    return { kind: "confirm", masked: null };
  }
}

export default async function UnsubscribePage({ searchParams }: PageProps<"/unsubscribe">) {
  const { token, error } = await searchParams;
  const value = typeof token === "string" ? token : "";
  const state: LinkState = value ? await inspect(value) : { kind: "invalid" };
  const manageLink = (
    <Link href="/settings#email" className="text-sm font-medium text-emerald-800 underline underline-offset-2">
      Log in to manage your email settings
    </Link>
  );

  return (
    <div className="mx-auto max-w-md">
      <Card>
        {state.kind === "invalid" ? (
          <>
            <h1 className="mb-2 text-xl font-semibold">This link can&apos;t be used</h1>
            <p className="mb-4 text-stone-700">It may be incomplete or out of date. Log in to manage your email settings.</p>
            {manageLink}
          </>
        ) : state.kind === "already" ? (
          <>
            <h1 className="mb-2 text-xl font-semibold">You&apos;re already unsubscribed from the daily brief email.</h1>
            <p className="mb-4 text-stone-700">You can turn emails back on in Settings.</p>
            {manageLink}
          </>
        ) : (
          <>
            <h1 className="mb-2 text-xl font-semibold">{EMAIL_UNSUBSCRIBE_TEXT}</h1>
            {error ? (
              <Alert tone="error" className="mb-4">
                We couldn&apos;t process that just now. Nothing changed. Try again.
              </Alert>
            ) : null}
            <p className="mb-6 text-stone-700">
              You&apos;ll stop receiving Investing Brief by email{state.masked ? ` at ${state.masked}` : ""}. Your account
              and archive stay as they are, and you can turn emails back on in Settings.
            </p>
            <form method="post" action="/api/unsubscribe" className="flex flex-wrap items-center gap-4">
              <input type="hidden" name="token" value={value} />
              <Button type="submit">{error ? "Try again" : "Unsubscribe"}</Button>
              <Link href="/" className="text-sm font-medium text-emerald-800 underline underline-offset-2">
                Keep my emails
              </Link>
            </form>
          </>
        )}
      </Card>
    </div>
  );
}
