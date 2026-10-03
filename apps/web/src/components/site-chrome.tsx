import Link from "next/link";
import { signOut } from "@/app/(auth)/actions";
import { NavLinks } from "@/components/nav-links";
import { APP_NAME, BRAND_WORDMARK, DISCLAIMER_SHORT } from "@/lib/constants";
import { createClient } from "@/lib/supabase/server";
import { LogoMark, buttonClass } from "@/components/ui";

async function isSignedIn(): Promise<boolean> {
  try {
    const supabase = await createClient();
    const { data } = await supabase.auth.getClaims();
    return Boolean(data?.claims?.sub);
  } catch {
    return false;
  }
}

const navLink =
  "inline-flex min-h-11 items-center rounded-lg px-3 text-sm text-fg-3 transition-colors hover:bg-hover hover:text-fg";

export async function SiteHeader() {
  const signedIn = await isSignedIn();

  return (
    <header className="border-b border-line bg-page">
      <div className="mx-auto flex max-w-[1200px] flex-wrap items-center gap-x-7 gap-y-2 px-4 py-3 sm:px-6">
        <Link
          href={signedIn ? "/dashboard" : "/"}
          className="flex min-h-11 items-center gap-2.5 text-[17px] font-bold tracking-[-0.01em] text-fg"
        >
          <LogoMark />
          {/* The wordmark is a placeholder, so screen readers get the product name instead. */}
          <span aria-hidden>{BRAND_WORDMARK}</span>
          <span className="sr-only">{APP_NAME} home</span>
        </Link>
        <nav aria-label="Main" className="flex flex-1 flex-wrap items-center gap-1">
          {signedIn ? (
            <>
              <NavLinks />
              <form action={signOut} className="ml-auto">
                <button type="submit" className={navLink}>
                  Sign out
                </button>
              </form>
            </>
          ) : (
            <span className="ml-auto flex items-center gap-2">
              <Link href="/login" className={navLink}>
                Log in
              </Link>
              <Link href="/signup" className={buttonClass("primary")}>
                Sign up
              </Link>
            </span>
          )}
        </nav>
      </div>
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="mt-16 border-t border-line">
      <div className="mx-auto max-w-[1200px] space-y-3 px-4 py-6 text-[13px] text-fg-4 sm:px-6">
        <p className="max-w-[680px] text-fg-3">
          <strong className="font-semibold text-fg-2">{DISCLAIMER_SHORT}</strong> {APP_NAME} is not a registered
          investment adviser or broker-dealer.{" "}
          <Link href="/legal/disclaimer" className="text-link underline underline-offset-2 hover:text-link-hover">
            Full disclaimer
          </Link>
        </p>
        <nav aria-label="Legal" className="flex flex-wrap gap-x-4">
          <Link href="/legal/terms" className="inline-flex min-h-11 items-center hover:text-fg">
            Terms
          </Link>
          <Link href="/legal/privacy" className="inline-flex min-h-11 items-center hover:text-fg">
            Privacy
          </Link>
          <Link href="/legal/disclaimer" className="inline-flex min-h-11 items-center hover:text-fg">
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
