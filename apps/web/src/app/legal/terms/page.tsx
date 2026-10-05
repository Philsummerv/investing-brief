import type { Metadata } from "next";
import Link from "next/link";
import { DISCLAIMER_SHORT, SMS_CONSENT_TEXT, TERMS_VERSION } from "@/lib/constants";

export const metadata: Metadata = { title: "Terms of Service" };

export default function TermsPage() {
  return (
    <>
      <h1>Terms of Service</h1>
      <p className="text-sm text-fg-3">Version {TERMS_VERSION}</p>

      <h2>1. What investingbrief.ai is</h2>
      <p>
        Investing Brief (&quot;we&quot;, &quot;us&quot;) is a publisher of general educational information and news
        summaries about securities you tell us you hold or follow. We publish a daily brief on our website, can notify
        you by email and/or text message when it&apos;s ready, and offer an educational chat assistant. {DISCLAIMER_SHORT}
      </p>

      <h2>2. What investingbrief.ai is not</h2>
      <ul>
        <li>We are not a registered investment adviser, broker-dealer, tax preparer, or law firm.</li>
        <li>We do not provide personalized recommendations to buy, sell, or hold any security, or on when to do so.</li>
        <li>We do not manage money, execute trades, or connect to your brokerage accounts.</li>
      </ul>
      <p>
        Please read the full <Link href="/legal/disclaimer">Disclaimer</Link>, which forms part of these Terms.
      </p>

      <h2>3. Your account</h2>
      <p>
        You must be at least 18 years old and a resident of the United States to use the service. You are responsible
        for keeping your login credentials secure and for the accuracy of the information you provide, including your
        holdings and questionnaire answers.
      </p>

      <h2>4. AI-generated content</h2>
      <p>
        Briefs and chat replies are produced with the help of AI models using third-party data sources. They may be
        incomplete, delayed, or inaccurate. Always verify information with the linked primary sources before relying on
        it.
      </p>

      <h2>5. Text messages</h2>
      <p>If you opt in to SMS delivery, you agree to the following: &quot;{SMS_CONSENT_TEXT}&quot;</p>

      <h2>6. Email</h2>
      <p>Every email includes an unsubscribe link. You can also change your delivery preferences in Settings.</p>

      <h2>7. Acceptable use</h2>
      <p>
        Don&apos;t misuse the service, attempt to access other users&apos; data, scrape or redistribute brief content,
        or use the service for any unlawful purpose.
      </p>

      <h2>8. Third-party content</h2>
      <p>
        Briefs summarize and link to news, filings, and other third-party content. We don&apos;t control and aren&apos;t
        responsible for third-party sites.
      </p>

      <h2>9. Disclaimer of warranties and limitation of liability</h2>
      <p>
        The service is provided &quot;as is&quot; without warranties of any kind. To the fullest extent permitted by
        law, we are not liable for any investment losses or other damages arising from your use of the service.
      </p>

      <h2>10. Changes and termination</h2>
      <p>
        We may update these Terms; material changes will be communicated and may require renewed acceptance. You may
        close your account at any time.
      </p>

      <h2>11. Contact</h2>
      <p>[Placeholder: company legal name, mailing address, and support email.]</p>
    </>
  );
}
