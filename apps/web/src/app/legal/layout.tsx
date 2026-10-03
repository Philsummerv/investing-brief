import Link from "next/link";

export default function LegalLayout({ children }: LayoutProps<"/legal">) {
  return (
    <div className="mx-auto max-w-3xl">
      <div role="note" className="mb-8 rounded-xl border-2 border-danger-line bg-danger-bg px-4 py-3 text-sm font-semibold text-danger">
        DRAFT — requires legal review. This placeholder text has not been reviewed by a lawyer and is not final.
      </div>
      <article className="space-y-4 leading-relaxed text-fg-2 [&_h1]:mb-2 [&_h1]:text-[34px] [&_h1]:font-bold [&_h1]:tracking-[-0.02em] [&_h1]:text-fg [&_h2]:mt-8 [&_h2]:text-lg [&_h2]:font-semibold [&_h2]:text-fg [&_li]:ml-5 [&_li]:list-disc [&_a]:text-link [&_a]:underline [&_a]:underline-offset-2">
        {children}
      </article>
      <nav aria-label="Legal documents" className="mt-12 flex flex-wrap gap-x-5 gap-y-2 border-t border-line pt-6 text-sm">
        <Link href="/legal/terms" className="text-link underline underline-offset-2 hover:text-link-hover">
          Terms of Service
        </Link>
        <Link href="/legal/privacy" className="text-link underline underline-offset-2 hover:text-link-hover">
          Privacy Policy
        </Link>
        <Link href="/legal/disclaimer" className="text-link underline underline-offset-2 hover:text-link-hover">
          Disclaimer
        </Link>
      </nav>
    </div>
  );
}
