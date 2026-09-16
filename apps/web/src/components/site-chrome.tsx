import Link from "next/link";
import { signOut } from "@/app/(auth)/actions";
import { APP_NAME, DISCLAIMER_SHORT } from "@/lib/constants";
import { createClient } from "@/lib/supabase/server";
import { buttonClass } from "@/components/ui";

async function isSignedIn(): Promise<boolean> {
  try {
    const supabase = await createClient();
    const { data } = await supabase.auth.getClaims();
    return Boolean(data?.claims?.sub);
  } catch {
    return false;
  }
}

export async function SiteHeader() {
  const signedIn = await isSignedIn();
  const navLink = "rounded-md px-3 py-2 text-sm text-stone-700 hover:bg-stone-100 hover:text-stone-900";

  return (
    <header className="border-b border-stone-200 bg-white">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-2 px-4 py-3">
        <Link href={signedIn ? "/dashboard" : "/"} className="flex items-center gap-2 font-semibold text-stone-900">
          <span aria-hidden className="inline-block h-5 w-5 rounded-sm bg-emerald-800" />
          {APP_NAME}
        </Link>
        <nav className="flex flex-wrap items-center gap-1">
          {signedIn ? (
            <>
              <Link href="/dashboard" className={navLink}>
                Dashboard
              </Link>
              <Link href="/briefs" className={navLink}>
                Briefs
              </Link>
              <Link href="/chat" className={navLink}>
                Chat
              </Link>
              <Link href="/settings" className={navLink}>
                Settings
              </Link>
              <form action={signOut}>
                <button type="submit" className={navLink}>
                  Sign out
                </button>
              </form>
            </>
          ) : (
            <>
              <Link href="/login" className={navLink}>
                Log in
              </Link>
              <Link href="/signup" className={buttonClass("primary", "ml-1")}>
                Sign up
              </Link>
            </>
          )}
        </nav>
      </div>
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="mt-16 border-t border-stone-200 bg-white">
      <div className="mx-auto max-w-5xl space-y-3 px-4 py-6 text-xs text-stone-500">
        <p className="text-stone-700">
          <strong className="font-semibold">{DISCLAIMER_SHORT}</strong> {APP_NAME} is not a registered investment
          adviser or broker-dealer.{" "}
          <Link href="/legal/disclaimer" className="underline underline-offset-2">
            Full disclaimer
          </Link>
        </p>
        <nav className="flex flex-wrap gap-4">
          <Link href="/legal/terms" className="hover:text-stone-800">
            Terms
          </Link>
          <Link href="/legal/privacy" className="hover:text-stone-800">
            Privacy
          </Link>
          <Link href="/legal/disclaimer" className="hover:text-stone-800">
            Disclaimer
          </Link>
        </nav>
        <p>
          &copy; {new Date().getFullYear()} {APP_NAME}
        </p>
      </div>
    </footer>
  );
}
