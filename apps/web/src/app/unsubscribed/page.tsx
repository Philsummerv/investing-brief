import type { Metadata } from "next";
import Link from "next/link";
import { Card } from "@/components/ui";

export const metadata: Metadata = { title: "Unsubscribe", robots: { index: false } };

// Copy from docs/front-end-spec.md §11.6.
const COPY = {
  success: {
    title: "You're unsubscribed",
    body: "You won't get the daily brief email anymore. This takes effect before your next scheduled email. Your briefs are still on the site whenever you log in. Account emails, like password resets, may still arrive.",
  },
  invalid: {
    title: "This link can't be used",
    body: "It may be incomplete or out of date. Log in to manage your email settings.",
  },
  error: {
    title: "Something went wrong",
    body: "We couldn't process your request, and nothing changed. Try the link from your email again in a few minutes, or log in to manage your email settings.",
  },
} as const;

export default async function UnsubscribedPage({ searchParams }: PageProps<"/unsubscribed">) {
  const { status } = await searchParams;
  const key = status === "success" || status === "invalid" ? status : "error";
  const copy = COPY[key];

  return (
    <div className="mx-auto max-w-md pt-4 sm:pt-10">
      <Card>
        <h1 className="mb-2 text-xl font-semibold text-fg">{copy.title}</h1>
        <p className="text-fg-2">{copy.body}</p>
        <Link href="/settings#email" className="mt-4 inline-block text-sm font-medium text-link underline underline-offset-2 hover:text-link-hover">
          Manage email settings
        </Link>
      </Card>
    </div>
  );
}
