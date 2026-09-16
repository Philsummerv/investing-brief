import { describe, expect, it } from "vitest";
import { parseInline, parseMarkdownLite } from "@/lib/markdown-lite";

describe("parseInline", () => {
  it("parses bold, italic, code and links", () => {
    expect(parseInline("A **bold** and *soft* `P/E` [SEC](https://www.sec.gov/x) end")).toEqual([
      { type: "text", value: "A " },
      { type: "bold", value: "bold" },
      { type: "text", value: " and " },
      { type: "italic", value: "soft" },
      { type: "text", value: " " },
      { type: "code", value: "P/E" },
      { type: "text", value: " " },
      { type: "link", text: "SEC", href: "https://www.sec.gov/x" },
      { type: "text", value: " end" },
    ]);
  });

  it("links bare URLs without trailing punctuation", () => {
    expect(parseInline("See https://investor.gov/page.")).toEqual([
      { type: "text", value: "See " },
      { type: "link", text: "https://investor.gov/page", href: "https://investor.gov/page" },
      { type: "text", value: "." },
    ]);
  });

  it("does not turn non-http link targets into links", () => {
    expect(parseInline("[x](javascript:alert(1))")).toEqual([{ type: "text", value: "[x](javascript:alert(1))" }]);
  });

  it("leaves lone asterisks and snake_case alone", () => {
    expect(parseInline("5 * 3 and risk_score")).toEqual([{ type: "text", value: "5 * 3 and risk_score" }]);
  });
});

describe("parseMarkdownLite", () => {
  it("splits paragraphs, headings and lists", () => {
    const blocks = parseMarkdownLite("## Key points\n- one\n- two\n\nFirst line\nsecond line\n\n1. a\n2) b");
    expect(blocks.map((b) => b.type)).toEqual(["heading", "list", "paragraph", "list"]);
    expect(blocks[1]).toEqual({
      type: "list",
      ordered: false,
      items: [[{ type: "text", value: "one" }], [{ type: "text", value: "two" }]],
    });
    expect(blocks[2]).toEqual({
      type: "paragraph",
      lines: [[{ type: "text", value: "First line" }], [{ type: "text", value: "second line" }]],
    });
    expect(blocks[3]).toMatchObject({ type: "list", ordered: true });
  });

  it("keeps the code-inserted disclaimer prefix as its own paragraph", () => {
    const blocks = parseMarkdownLite(
      "Educational information only — not investment, tax, or legal advice.\n\nA P/E ratio compares…",
    );
    expect(blocks).toHaveLength(2);
  });
});
