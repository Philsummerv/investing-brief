import { describe, expect, it } from "vitest";
import type { BriefSectionItem } from "@/lib/brief";
import {
  CHAT_PREFILL_MAX,
  FIGURE_GLOSSARY,
  FORBIDDEN_FIGURE_WORDS,
  GLOSSARY_LEVELS,
  MAX_MARKED_TERMS,
  askInChatHref,
  buildTermMatcher,
  chatPrefill,
  glossaryLevel,
  markTerms,
  shiftLevel,
  sourceLabel,
  termExplanationsOn,
  type FigureId,
  type GlossaryEntry,
  type TermSegment,
} from "@/lib/glossary";
import { GLOSSARY, GLOSSARY_BY_ID, GLOSSARY_MATCHER, GLOSSARY_VERSION, figureExplanation, markCardTerms } from "@/lib/glossary-data";

const entry = (id: string, aliases: string[]): GlossaryEntry => ({
  id,
  term: id,
  aliases,
  figures: [],
  kb: null,
  sources: ["https://www.investor.gov/"],
  text: { beginner: "b", intermediate: "i", advanced: "a" },
});

const MATCHER = buildTermMatcher([
  entry("eps", ["EPS", "earnings per share"]),
  entry("beta", ["beta"]),
  entry("etf", ["ETF", "exchange-traded fund"]),
  entry("dividend", ["dividend"]),
  entry("dividend_yield", ["dividend yield"]),
  entry("gaap", ["GAAP", "non-GAAP"]),
  entry("form_10k", ["10-K"]),
  entry("pe", ["P/E"]),
  entry("sp500", ["S&P 500"]),
  entry("fed", ["Fed", "Federal Reserve"]),
  entry("fed_funds", ["federal funds rate", "Fed funds rate"]),
]);

/** The marked ids of one text, in order. */
const ids = (segments: TermSegment[]) => segments.flatMap((s) => (typeof s === "string" ? [] : [s.id]));
const joined = (segments: TermSegment[]) => segments.map((s) => (typeof s === "string" ? s : s.text)).join("");
const one = (text: string) => markTerms([text], MATCHER)[0];

describe("the curated glossary data (Story 11.2 AC1-AC2)", () => {
  it("has a version and at least 60 terms with unique ids", () => {
    expect(GLOSSARY_VERSION).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    expect(GLOSSARY.length).toBeGreaterThanOrEqual(60);
    expect(new Set(GLOSSARY.map((e) => e.id)).size).toBe(GLOSSARY.length);
  });

  it("gives every term three explanations of at most 60 words, a source, and no advice or signal words", () => {
    for (const e of GLOSSARY) {
      expect(e.aliases.length, e.id).toBeGreaterThan(0);
      expect(e.sources.length, e.id).toBeGreaterThan(0);
      for (const level of GLOSSARY_LEVELS) {
        const text = e.text[level];
        expect(text.split(/\s+/).filter(Boolean).length, `${e.id} ${level}`).toBeLessThanOrEqual(60);
        expect(text.length, `${e.id} ${level}`).toBeGreaterThan(20);
        for (const word of FORBIDDEN_FIGURE_WORDS) {
          expect(new RegExp(`\\b${word}\\b`, "i").test(text), `${e.id} ${level} uses "${word}"`).toBe(false);
        }
      }
    }
  });

  it("covers every stock-card figure (AC6), at the reader's level", () => {
    for (const id of Object.keys(FIGURE_GLOSSARY) as FigureId[]) {
      const covering = GLOSSARY.find((e) => e.figures.includes(id));
      expect(covering, id).toBeDefined();
      expect(figureExplanation(id, "advanced")).toBe(covering!.text.advanced);
    }
    expect(figureExplanation("pe", "beginner")).toBe(GLOSSARY_BY_ID.get("pe")!.text.beginner);
  });

  it("marks the PRD's example terms in real brief wording", () => {
    const [segments] = markTerms(
      ["The company raised guidance after EPS topped the consensus estimate; its 10-Q lists new risk factors and the Fed held the federal funds rate."],
      GLOSSARY_MATCHER,
    );
    expect(ids(segments)).toEqual(["guidance", "eps", "consensus", "form_10q", "risk_factors", "fed", "fed_funds"]);
  });
});

describe("markTerms (Story 11.2 AC3)", () => {
  it("keeps the text exactly and marks whole words only", () => {
    const text = "Its EPS rose; EPSILON and keps are not terms.";
    expect(joined(one(text))).toBe(text);
    expect(ids(one(text))).toEqual(["eps"]);
  });

  it("marks only the first use of each term across a card's texts", () => {
    const [a, b] = markTerms(["EPS was $2. EPS beat.", "Earnings per share and beta."], MATCHER);
    expect(ids(a)).toEqual(["eps"]);
    expect(ids(b)).toEqual(["beta"]);
    expect(a).toEqual([{ text: "EPS", id: "eps" }, " was $2. EPS beat."]);
  });

  it("is case-aware: capitalised aliases as written, lowercase ones also at a sentence start, never in ALL CAPS", () => {
    expect(ids(one("eps and Eps"))).toEqual([]);
    expect(ids(one("Beta is 1.2"))).toEqual(["beta"]);
    expect(ids(one("BETA shares rose"))).toEqual([]); // a ticker, not the term
    expect(ids(one("he was fed up"))).toEqual([]);
    expect(ids(one("the Fed met"))).toEqual(["fed"]);
  });

  it("prefers the longest alias and allows plurals", () => {
    expect(one("A dividend yield of 3%")).toEqual(["A ", { text: "dividend yield", id: "dividend_yield" }, " of 3%"]);
    expect(ids(one("Two ETFs and exchange-traded funds"))).toEqual(["etf"]);
    expect(ids(one("Both 10-Ks"))).toEqual(["form_10k"]);
    expect(ids(one("The Fed funds rate"))).toEqual(["fed_funds"]);
  });

  it("never marks inside numbers, hyphenated words or other words", () => {
    expect(ids(one("Form 110-K and 10-KA"))).toEqual([]);
    expect(ids(one("non-GAAP results"))).toEqual(["gaap"]); // the non-GAAP alias, as a whole
    expect(one("non-GAAP results")[0]).toEqual({ text: "non-GAAP", id: "gaap" });
    expect(ids(one("a P/E of 20 and the S&P 500"))).toEqual(["pe", "sp500"]);
  });

  it("stops after the per-card limit", () => {
    const matcher = buildTermMatcher(Array.from({ length: 12 }, (_, i) => entry(`t${i}`, [`term${i}x`])));
    const text = Array.from({ length: 12 }, (_, i) => `term${i}x`).join(" ");
    expect(ids(markTerms([text], matcher)[0])).toHaveLength(MAX_MARKED_TERMS);
  });

  it("returns a text without terms as one string", () => {
    expect(markTerms(["", "Nothing here."], MATCHER)).toEqual([[""], ["Nothing here."]]);
  });
});

describe("markCardTerms", () => {
  const item = (summary: string, link_to_company = ""): BriefSectionItem => ({
    headline: "EPS headline",
    summary,
    importance: 3,
    category: "",
    link_to_company,
    attribution: "",
    source_urls: [],
    published_at: null,
    event_date: null,
    filing_change_id: null,
  });

  it("follows reading order, never marks headlines, and counts the link line only on macro items", () => {
    const marked = markCardTerms([
      { key: "company", items: [item("No terms.", "EPS hidden here")] },
      { key: "macro", items: [item("The CPI report.", "Its EPS and CPI.")] },
    ]);
    expect(ids(marked[0][0].summary)).toEqual([]);
    expect(ids(marked[0][0].link)).toEqual([]);
    expect(ids(marked[1][0].summary)).toEqual(["cpi"]);
    expect(ids(marked[1][0].link)).toEqual(["eps"]);
  });
});

describe("levels, settings and chat links", () => {
  it("uses the questionnaire's experience level, beginner when missing", () => {
    expect(glossaryLevel({ experience: "advanced" })).toBe("advanced");
    expect(glossaryLevel({ experience: "expert" })).toBe("beginner");
    expect(glossaryLevel(null)).toBe("beginner");
    expect(glossaryLevel(undefined)).toBe("beginner");
  });

  it("shows explanations unless the reader turned them off", () => {
    expect(termExplanationsOn({ chat_glossary: false })).toBe(false);
    expect(termExplanationsOn({ chat_glossary: true })).toBe(true);
    expect(termExplanationsOn({})).toBe(true);
    expect(termExplanationsOn(null)).toBe(true);
  });

  it("steps between levels and stops at the ends", () => {
    expect(shiftLevel("beginner", -1)).toBeNull();
    expect(shiftLevel("beginner", 1)).toBe("intermediate");
    expect(shiftLevel("advanced", 1)).toBeNull();
  });

  it("builds the Ask in chat link and cleans the prefill", () => {
    expect(askInChatHref("P/E ratio")).toBe("/chat?q=What%20is%20P%2FE%20ratio%3F");
    expect(chatPrefill("What is P/E ratio?")).toBe("What is P/E ratio?");
    expect(chatPrefill(["  a\u0000b  ", "ignored"])).toBe("a b");
    expect(chatPrefill(undefined)).toBe("");
    expect(chatPrefill("x".repeat(500))).toHaveLength(CHAT_PREFILL_MAX);
  });

  it("labels sources by site", () => {
    expect(sourceLabel("https://www.investor.gov/introduction-investing")).toBe("investor.gov");
    expect(sourceLabel("not a url")).toBe("Source");
  });
});
