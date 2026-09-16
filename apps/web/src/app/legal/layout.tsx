import Link from "next/link";

export default function LegalLayout({ children }: LayoutProps<"/legal">) {
  return (
    <div className="mx-auto max-w-3xl">
      <div role="note" className="mb-8 rounded-md border-2 border-red-300 bg-red-50 px-4 py-3 text-sm font-semibold text-red-900">
        DRAFT — requires legal review. This placeholder text has not been reviewed by a lawyer and is not final.
      </div>
      <article className="space-y-4 leading-relaxed text-stone-700 [&_h1]:mb-2 [&_h1]:text-3xl [&_h1]:font-semibold [&_h1]:tracking-tight [&_h1]:text-stone-900 [&_h2]:mt-8 [&_h2]:text-lg [&_h2]:font-semibold [&_h2]:text-stone-900 [&_li]:ml-5 [&_li]:list-disc">
        {children}
      </article>
      <nav className="mt-12 flex gap-4 border-t border-stone-200 pt-6 text-sm">
        <Link href="/legal/terms" className="text-emerald-800 underline underline-offset-2">
          Terms of Service
        </Link>
        <Link href="/legal/privacy" className="text-emerald-800 underline underline-offset-2">
          Privacy Policy
        </Link>
        <Link href="/legal/disclaimer" className="text-emerald-800 underline underline-offset-2">
          Disclaimer
        </Link>
      </nav>
    </div>
  );
}
