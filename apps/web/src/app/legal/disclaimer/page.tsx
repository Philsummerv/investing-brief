import type { Metadata } from "next";
import { DISCLAIMER_LONG, DISCLAIMER_SHORT, DISCLAIMER_VERSION } from "@/lib/constants";

export const metadata: Metadata = { title: "Disclaimer" };

export default function DisclaimerPage() {
  return (
    <>
      <h1>Disclaimer</h1>
      <p className="text-sm text-stone-500">Version {DISCLAIMER_VERSION}</p>

      <p className="rounded-md border border-stone-200 bg-white p-4 font-medium text-stone-900">{DISCLAIMER_LONG}</p>

      <h2>Educational information only</h2>
      <p>
        {DISCLAIMER_SHORT} Briefs and chat replies explain what happened, why it may matter, and concepts and trade-offs
        to consider. They do not tell you what to buy, sell, or hold, when to trade, what price a security will reach, or
        how to allocate your money.
      </p>

      <h2>Personalization is not advice</h2>
      <p>
        We use your holdings and questionnaire answers to decide which news to include and how to explain it. This
        tailoring is not an assessment of the suitability of any investment for you.
      </p>

      <h2>Accuracy</h2>
      <p>
        Content is generated with the help of AI models from third-party data and may contain errors or omissions, or be
        delayed. Market data may not be real time. Check the linked primary sources.
      </p>

      <h2>Risk</h2>
      <p>
        All investing involves risk, including the possible loss of principal. Past performance does not guarantee future
        results.
      </p>

      <h2>Talk to a professional</h2>
      <p>
        Before making investment, tax, or legal decisions, consider consulting a licensed financial professional, tax
        professional, or attorney who can consider your full situation.
      </p>
    </>
  );
}
