import Link from "next/link";
import { ButtonLink, ImportancePill, linkClass } from "@/components/ui";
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
      body: "Your brief is ready on your dashboard each trading morning, with news, filings, and upcoming events for your holdings. Past briefs stay in your archive.",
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
    {
      title: "Everything in one place",
      body: sms
        ? "Read today's brief, look back through past briefs, and ask follow-up questions in chat. Want a heads-up? Get an optional short summary by email or text."
        : "Read today's brief, look back through past briefs, and ask follow-up questions in chat. Want a heads-up? Get an optional short summary by email. Text alerts are coming soon.",
    },
    {
      title: "Explanations at your level",
      body: "Beginners get the terms defined; experienced investors get straight to the point.",
    },
  ];

  return (
    <div className="space-y-20">
      <section className="flex flex-wrap items-center gap-12 pt-6 sm:pt-12">
        <div className="min-w-0 flex-[1_1_460px]">
          <p className="mb-4 inline-block rounded-full border border-line-2 px-3 py-1 text-[13px] text-fg-3">
            Daily research brief · Private beta · by invitation only
          </p>
          <h1 className="max-w-3xl text-[38px] font-bold leading-[1.06] tracking-[-0.03em] text-fg sm:text-[52px]">
            A short morning brief on the stocks and funds you own
          </h1>
          <p className="mt-5 max-w-xl text-lg text-fg-3">
            News, SEC filings, and upcoming events for your holdings, summarized in plain English with a source for
            every item. Ready on your dashboard every trading day, with an optional{" "}
            {sms ? "email or text" : "email"} heads-up.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <ButtonLink href="/signup" className="px-6 text-base">
              Sign up with your invite
            </ButtonLink>
            <ButtonLink href="/login" variant="secondary" className="px-6 text-base">
              Log in
            </ButtonLink>
          </div>
          <p className="mt-4 text-sm text-fg-3">{DISCLAIMER_SHORT}</p>
        </div>
        <BriefPreview />
      </section>

      <section aria-labelledby="how-heading">
        <h2 id="how-heading" className="mb-6 text-[28px] font-bold tracking-[-0.02em] text-fg sm:text-[32px]">
          How it works
        </h2>
        <ol className="grid gap-4 md:grid-cols-3">
          {steps.map((step, i) => (
            <li key={step.title} className="rounded-[18px] border border-line bg-card p-6">
              <span className="font-mono font-semibold text-accent">{String(i + 1).padStart(2, "0")}</span>
              <h3 className="mb-1.5 mt-2.5 text-xl font-semibold text-fg">{step.title}</h3>
              <p className="leading-relaxed text-fg-3">{step.body}</p>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="features-heading">
        <h2 id="features-heading" className="mb-6 text-[28px] font-bold tracking-[-0.02em] text-fg sm:text-[32px]">
          Built to inform, not to push
        </h2>
        <div className="grid gap-4 sm:grid-cols-2">
          {features.map((f) => (
            <div key={f.title} className="rounded-[18px] border border-line bg-card p-6">
              <h3 className="mb-1.5 text-lg font-semibold text-fg">{f.title}</h3>
              <p className="leading-relaxed text-fg-3">{f.body}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="rounded-[22px] border border-line bg-card p-6 sm:p-8">
        <h2 className="mb-3 text-xl font-semibold tracking-[-0.01em] text-fg">What investingbrief.ai doesn&apos;t do</h2>
        <p className="max-w-3xl leading-relaxed text-fg-3">
          We don&apos;t tell you what to buy, sell, or hold, predict prices, or manage your money. We explain what
          happened and why it may matter, so you can make your own decisions or have better conversations with a licensed
          professional. Read the{" "}
          <Link href="/legal/disclaimer" className={linkClass}>
            full disclaimer
          </Link>
          .
        </p>
      </section>

      <section className="text-center">
        <h2 className="mb-5 text-2xl font-bold tracking-[-0.02em] text-fg">Start with the holdings you already have</h2>
        <ButtonLink href="/signup" className="px-6 text-base">
          Sign up with your invite
        </ButtonLink>
      </section>
    </div>
  );
}

const PREVIEW_SECTIONS = [
  { title: "Company", square: "bg-cat-company", rule: "border-t-cat-company" },
  { title: "Sector & industry", square: "bg-cat-sector", rule: "border-t-cat-sector" },
  { title: "Macro & policy", square: "bg-cat-macro", rule: "border-t-cat-macro" },
  { title: "Market commentary", square: "bg-cat-commentary", rule: "border-t-cat-commentary" },
];

/** Decorative outline of one stock card: the four sections in order, with grey bars instead of made-up news. */
function BriefPreview() {
  return (
    <div
      aria-hidden
      className="min-w-0 flex-[1_1_380px] overflow-hidden rounded-[22px] border border-t-[6px] border-line-3 border-t-accent bg-card shadow-card"
    >
      <div className="flex items-center gap-3 border-b border-line-2 bg-raised px-5 py-4">
        <span className="h-10 w-10 rounded-xl border border-line-2 bg-hover" />
        <span className="space-y-1.5">
          <span className="block h-3 w-16 rounded bg-line-3" />
          <span className="block h-2.5 w-28 rounded bg-line-2" />
        </span>
      </div>
      <div className="flex flex-col gap-4 px-5 pb-5 pt-2">
        {PREVIEW_SECTIONS.map((s, i) => (
          <div key={s.title} className={`border-t-2 pt-3 ${s.rule}`}>
            <p className="mb-2.5 flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.08em] text-fg-3">
              <span className={`h-2 w-2 rounded-[2px] ${s.square}`} />
              {s.title}
            </p>
            {i < 2 ? (
              <div className="space-y-2">
                <span className="block h-3 w-4/5 rounded bg-line-3" />
                <span className="block h-2.5 w-full rounded bg-line-2" />
                <ImportancePill label={`Importance ${4 - i}/5`} className="mt-1" />
              </div>
            ) : (
              <span className="block text-sm text-fg-4">
                {s.title === "Market commentary" ? "This part of the brief is coming soon." : "Nothing new"}
              </span>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
