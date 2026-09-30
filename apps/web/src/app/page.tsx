import Link from "next/link";
import { ButtonLink } from "@/components/ui";
import { DISCLAIMER_SHORT } from "@/lib/constants";
import { personalizationMode, smsEnabled } from "@/lib/flags";

export default function Home() {
  const goalAware = personalizationMode() === "goal_aware";
  const sms = smsEnabled();

  const steps = [
    {
      title: "Add what you own",
      body: "Search for tickers or import a CSV export from Fidelity, Schwab, or Robinhood. No brokerage logins, ever.",
    },
    {
      title: "Tell us how you like to read",
      body: goalAware
        ? "Your goals, time horizon, experience level, and the topics you care about shape how each brief is framed."
        : "Your experience level, preferred length and tone, and the topics you care about shape how each brief reads.",
    },
    {
      title: "Read your brief each morning",
      body: "At the time you choose, get a short summary of news, filings, and upcoming events for your holdings.",
    },
  ];

  const features = [
    {
      title: "Only what's relevant",
      body: goalAware
        ? "Items are ranked by how significant the news is and how much of your portfolio it touches. Quiet days stay short."
        : "Your holdings decide which companies appear, and the most significant news comes first. Quiet days stay short.",
    },
    {
      title: "Sources on every item",
      body: "Each summary links to the filing, press release, or article it's based on, so you can check the details yourself.",
    },
    sms
      ? {
          title: "Email or text",
          body: "Choose your delivery time and channel. Ask follow-up questions in plain English in the web chat.",
        }
      : {
          title: "In your inbox",
          body: "Choose your delivery time. Ask follow-up questions in plain English in the web chat. Text delivery is coming soon.",
        },
    {
      title: "Explanations at your level",
      body: "Beginners get the terms defined; experienced investors get straight to the point.",
    },
  ];

  return (
    <div className="space-y-20">
      <section className="pt-6 text-center">
        <p className="mb-4 text-sm font-medium uppercase tracking-wide text-emerald-800">Daily research brief</p>
        <h1 className="mx-auto max-w-3xl text-4xl font-semibold tracking-tight text-stone-900 sm:text-5xl">
          A short morning brief on the stocks and funds you own
        </h1>
        <p className="mx-auto mt-5 max-w-2xl text-lg text-stone-600">
          News, SEC filings, and upcoming events for your holdings, summarized in plain English with a source for every
          item. Delivered by {sms ? "email or text" : "email"} on trading days.
        </p>
        <div className="mt-8 flex flex-wrap justify-center gap-3">
          <ButtonLink href="/signup" className="px-6 py-3 text-base">
            Sign up with your invite
          </ButtonLink>
          <ButtonLink href="/login" variant="secondary" className="px-6 py-3 text-base">
            Log in
          </ButtonLink>
        </div>
        <p className="mt-3 text-sm text-stone-600">Private beta · by invitation only</p>
        <p className="mt-2 text-sm text-stone-600">{DISCLAIMER_SHORT}</p>
      </section>

      <section aria-labelledby="how-heading">
        <h2 id="how-heading" className="mb-8 text-center text-2xl font-semibold tracking-tight">
          How it works
        </h2>
        <ol className="grid gap-6 md:grid-cols-3">
          {steps.map((step, i) => (
            <li key={step.title} className="rounded-lg border border-stone-200 bg-white p-6">
              <span className="mb-3 flex h-8 w-8 items-center justify-center rounded-full bg-emerald-800 text-sm font-semibold text-white">
                {i + 1}
              </span>
              <h3 className="mb-2 font-semibold text-stone-900">{step.title}</h3>
              <p className="text-sm leading-relaxed text-stone-600">{step.body}</p>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="features-heading">
        <h2 id="features-heading" className="mb-8 text-center text-2xl font-semibold tracking-tight">
          Built to inform, not to push
        </h2>
        <div className="grid gap-6 sm:grid-cols-2">
          {features.map((f) => (
            <div key={f.title} className="rounded-lg border border-stone-200 bg-white p-6">
              <h3 className="mb-2 font-semibold text-stone-900">{f.title}</h3>
              <p className="text-sm leading-relaxed text-stone-600">{f.body}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="rounded-lg border border-stone-200 bg-white p-8">
        <h2 className="mb-3 text-xl font-semibold tracking-tight">What Investing Brief doesn&apos;t do</h2>
        <p className="leading-relaxed text-stone-600">
          We don&apos;t tell you what to buy, sell, or hold, predict prices, or manage your money. We explain what
          happened and why it may matter, so you can make your own decisions or have better conversations with a licensed
          professional. Read the{" "}
          <Link href="/legal/disclaimer" className="text-emerald-800 underline underline-offset-2">
            full disclaimer
          </Link>
          .
        </p>
      </section>

      <section className="text-center">
        <h2 className="mb-4 text-2xl font-semibold tracking-tight">Start with the holdings you already have</h2>
        <ButtonLink href="/signup" className="px-6 py-3 text-base">
          Sign up with your invite
        </ButtonLink>
      </section>
    </div>
  );
}
