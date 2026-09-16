import type { Metadata } from "next";
import { TERMS_VERSION } from "@/lib/constants";

export const metadata: Metadata = { title: "Privacy Policy" };

export default function PrivacyPage() {
  return (
    <>
      <h1>Privacy Policy</h1>
      <p className="text-sm text-stone-500">Version {TERMS_VERSION}</p>

      <h2>Information we collect</h2>
      <ul>
        <li>Account information: email address, password (stored hashed by our authentication provider).</li>
        <li>
          Investing profile: the holdings and watchlist tickers you enter (with optional share counts or weights and
          account category), and your questionnaire answers.
        </li>
        <li>Contact preferences: delivery channel and time, timezone, and mobile number if you choose SMS.</li>
        <li>Consent records: the text you agreed to, when, and the IP address and browser user agent used.</li>
        <li>Chat messages you send and the assistant&apos;s replies.</li>
        <li>Delivery logs for emails and text messages.</li>
      </ul>
      <p>
        We do not collect Social Security numbers, brokerage account numbers, or brokerage login credentials. Broker CSV
        files you import are read in your browser; only matched ticker symbols and share counts are saved.
      </p>

      <h2>How we use it</h2>
      <ul>
        <li>To research the securities you hold and compose and deliver your brief.</li>
        <li>To tailor the depth, length, and format of explanations to the preferences you give us.</li>
        <li>To operate the chat assistant, prevent abuse, and keep records required by law.</li>
      </ul>

      <h2>Service providers</h2>
      <p>
        We share data with vendors that help us run the service, such as hosting and database providers, AI model
        providers, email and SMS delivery providers, and market data vendors. [Placeholder: list vendors.] We do not
        sell your personal information.
      </p>

      <h2>Your California privacy rights (CCPA/CPRA)</h2>
      <p>
        California residents may request to know, access, correct, or delete their personal information, and to opt out
        of the sale or sharing of personal information. We do not sell or share personal information for cross-context
        behavioral advertising. We will not discriminate against you for exercising these rights. [Placeholder: request
        method and verification process.]
      </p>

      <h2>Retention</h2>
      <p>
        We keep account data while your account is open. Consent and message records may be retained longer where
        required for legal compliance. [Placeholder: retention periods.]
      </p>

      <h2>Security</h2>
      <p>
        Data is encrypted in transit, and access to user tables is restricted per user with row-level security. No
        system is perfectly secure.
      </p>

      <h2>Contact</h2>
      <p>[Placeholder: privacy contact email and mailing address.]</p>
    </>
  );
}
