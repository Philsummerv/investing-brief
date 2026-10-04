import type { Metadata } from "next";
import Link from "next/link";
import { Alert, Button, Card } from "@/components/ui";
import { EMAIL_UNSUBSCRIBE_TEXT } from "@/lib/constants";
import { inspectUnsubscribeToken } from "@/lib/unsubscribe-inspect";

export const metadata: Metadata = { title: "Unsubscribe", robots: { index: false } };

// Confirmation page for email footer links. The GET only reads (see inspectUnsubscribeToken);
// the button POSTs to /api/unsubscribe, which is the only thing that unsubscribes.
export default async function UnsubscribePage({ searchParams }: PageProps<"/unsubscribe">) {
  const { token, error } = await searchParams;
  const value = typeof token === "string" ? token : "";
  const state = await inspectUnsubscribeToken(value);
  const manageLink = (
    <Link href="/settings#email" className="text-sm font-medium text-link underline underline-offset-2 hover:text-link-hover">
      Log in to manage your email settings
    </Link>
  );

  return (
    <div className="mx-auto max-w-md pt-4 sm:pt-10">
      <Card>
        {state.kind === "invalid" ? (
          <>
            <h1 className="mb-2 text-xl font-semibold text-fg">This link can&apos;t be used</h1>
            <p className="mb-4 text-fg-2">It may be incomplete or out of date. Log in to manage your email settings.</p>
            {manageLink}
          </>
        ) : state.kind === "already" ? (
          <>
            <h1 className="mb-2 text-xl font-semibold text-fg">You&apos;re already unsubscribed from the daily brief email.</h1>
            <p className="mb-4 text-fg-2">Your briefs are still on the site, and you can turn emails back on in Settings.</p>
            {manageLink}
          </>
        ) : (
          <>
            <h1 className="mb-2 text-xl font-semibold text-fg">{EMAIL_UNSUBSCRIBE_TEXT}</h1>
            {error ? (
              <Alert tone="error" className="mb-4">
                We couldn&apos;t process that just now. Nothing changed. Try again.
              </Alert>
            ) : null}
            <p className="mb-6 text-fg-2">
              You&apos;ll stop getting the daily brief email{state.masked ? ` at ${state.masked}` : ""}. Your account and
              your briefs stay on the site, and you can turn emails back on in Settings.
            </p>
            <form method="post" action="/api/unsubscribe" className="flex flex-wrap items-center gap-4">
              <input type="hidden" name="token" value={value} />
              <Button type="submit">{error ? "Try again" : "Unsubscribe"}</Button>
              <Link href="/" className="text-sm font-medium text-link underline underline-offset-2 hover:text-link-hover">
                Keep my emails
              </Link>
            </form>
          </>
        )}
      </Card>
    </div>
  );
}
