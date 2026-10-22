"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { buttonClass, cn } from "@/components/ui";

const LINKS = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/briefs", label: "Briefs" },
  { href: "/chat", label: "Chat" },
  { href: "/settings", label: "Settings" },
];

const navLinkClass =
  "inline-flex min-h-11 items-center rounded-lg px-3 text-sm text-fg-3 transition-colors hover:bg-hover hover:text-fg";

/** Signed-in main navigation; marks the current section with aria-current. */
export function NavLinks() {
  const pathname = usePathname();
  return (
    <>
      {LINKS.map(({ href, label }) => {
        const current = pathname === href || pathname.startsWith(`${href}/`);
        return (
          <Link
            key={href}
            href={href}
            aria-current={current ? "page" : undefined}
            className={cn(navLinkClass, current && "bg-hover font-medium text-fg")}
          >
            {label}
          </Link>
        );
      })}
    </>
  );
}

/**
 * Signed-out header links. "Sign up" is hidden on /signup itself: it pointed at /signup without the invite, so
 * tapping it there dropped the invite instead of submitting the form.
 */
export function GuestLinks() {
  const pathname = usePathname();
  return (
    <>
      <Link href="/login" className={navLinkClass}>
        Log in
      </Link>
      {pathname === "/signup" ? null : (
        <Link href="/signup" className={buttonClass("primary")}>
          Sign up
        </Link>
      )}
    </>
  );
}
