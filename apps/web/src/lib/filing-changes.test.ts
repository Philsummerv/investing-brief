import { describe, expect, it } from "vitest";
import { filingChangePath, parseBriefContent } from "@/lib/brief";
import { changesBySection, filingLabel, parseFilingChangeSummary } from "@/lib/filing-changes";

const NEW_URL = "https://www.sec.gov/Archives/edgar/data/320193/000032019326000110/aapl-20260627.htm";
const PRIOR_URL = "https://www.sec.gov/Archives/edgar/data/320193/000032019325000077/aapl-20250628.htm";
const ID = "9b2f0f7e-0000-4000-8000-000000000001";

const cites = [
  { filing: "new", section_title: "Item 1A. Risk Factors", url: NEW_URL },
  { filing: "prior", section_title: "Item 1A. Risk Factors", url: PRIOR_URL },
];

const summary = {
  symbol: "AAPL",
  form: "10-Q",
  filing: { form: "10-Q", accession: "0000320193-26-000110", filed_at: "2026-09-15", report_date: "2026-06-27", url: NEW_URL },
  prior: { form: "10-Q", accession: "0000320193-25-000077", filed_at: "2025-08-01", report_date: "2025-06-28", url: PRIOR_URL },
  headline: "New 10-Q: 1 risk factor added; Legal Proceedings changed",
  overview: "Apple added a risk factor about export controls.",
  importance: 3,
  changes: [
    { section: "legal_proceedings", kind: "changed", summary: "The Epic case moved to the Supreme Court.", cites },
    { section: "risk_factors", kind: "added", summary: "Added a risk factor about export controls.", cites },
    { section: "nonsense", kind: "added", summary: "Dropped: unknown section.", cites },
  ],
  sections_compared: ["risk_factors", "legal_proceedings", "mdna"],
  figures_only_updates: 2,
  truncated: false,
};

describe("filing change summaries (Story 8.2)", () => {
  it("parses a stored summary and drops a malformed change instead of failing", () => {
    const parsed = parseFilingChangeSummary(summary);
    expect(parsed?.symbol).toBe("AAPL");
    expect(parsed?.changes).toHaveLength(2);
    expect(parsed?.importance).toBe(3);
  });

  it("groups changes by section in the fixed order, leaving out empty sections", () => {
    const parsed = parseFilingChangeSummary(summary)!;
    expect(changesBySection(parsed).map((g) => g.key)).toEqual(["risk_factors", "legal_proceedings"]);
  });

  it("rejects rows that are not a summary or link nowhere safe", () => {
    expect(parseFilingChangeSummary({})).toBeNull();
    expect(parseFilingChangeSummary([])).toBeNull();
    expect(parseFilingChangeSummary(null)).toBeNull();
    expect(parseFilingChangeSummary({ ...summary, filing: { ...summary.filing, url: "javascript:alert(1)" } })).toBeNull();
  });

  it("labels a filing by form and date as written", () => {
    expect(filingLabel({ form: "10-Q", filed_at: "2025-08-01" })).toBe("the 10-Q filed Aug 1, 2025");
    expect(filingLabel({ form: "10-K", filed_at: "" })).toBe("the 10-K");
  });

  it("links a brief item to its change summary only with a valid id", () => {
    expect(filingChangePath(ID)).toBe(`/briefs/filings/${ID}`);
    expect(filingChangePath("../admin")).toBeNull();
    expect(filingChangePath(null)).toBeNull();
  });

  it("reads filing_change_id on brief items, and null on older briefs", () => {
    const item = {
      headline: "New 10-Q: 1 risk factor added",
      summary: "Apple added a risk factor about export controls.",
      importance: 3,
      category: "filing",
      link_to_company: "",
      attribution: "",
      source_urls: [NEW_URL, PRIOR_URL],
    };
    const brief = {
      title: "t",
      intro: "",
      market: null,
      items: [],
      quiet_holdings: [],
      upcoming: [],
      learning_note: null,
      email_teaser: "",
      holdings: [
        {
          symbol: "AAPL",
          materiality: 3,
          coverage: "full",
          sections: { company: [{ ...item, filing_change_id: ID }, item, { ...item, filing_change_id: "x" }] },
        },
      ],
    };
    const company = parseBriefContent(brief, "format_only")!.holdings[0].sections.company;
    expect(company.map((i) => i.filing_change_id)).toEqual([ID, null, null]);
  });
});
