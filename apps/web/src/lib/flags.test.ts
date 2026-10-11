import { afterEach, describe, expect, it } from "vitest";
import {
  filingChangesVisibleTo,
  glossaryVisibleTo,
  isAdminEmail,
  parseBooleanFlag,
  parsePersonalizationMode,
  personalizationMode,
  smsEnabled,
} from "@/lib/flags";

describe("parsePersonalizationMode", () => {
  it("defaults to format_only", () => {
    expect(parsePersonalizationMode(undefined)).toBe("format_only");
    expect(parsePersonalizationMode("")).toBe("format_only");
    expect(parsePersonalizationMode("GOAL_AWARE")).toBe("format_only");
    expect(parsePersonalizationMode("something")).toBe("format_only");
  });

  it("accepts goal_aware", () => {
    expect(parsePersonalizationMode("goal_aware")).toBe("goal_aware");
    expect(parsePersonalizationMode("format_only")).toBe("format_only");
  });
});

describe("parseBooleanFlag", () => {
  it("is only on for true", () => {
    expect(parseBooleanFlag("true")).toBe(true);
    expect(parseBooleanFlag(" TRUE ")).toBe(true);
    for (const v of [undefined, "", "false", "1", "yes"]) expect(parseBooleanFlag(v)).toBe(false);
  });
});

describe("env-backed flags", () => {
  const saved = { ...process.env };
  afterEach(() => {
    process.env = { ...saved };
  });

  it("default to format_only and SMS disabled", () => {
    delete process.env.NEXT_PUBLIC_PERSONALIZATION_MODE;
    delete process.env.NEXT_PUBLIC_SMS_ENABLED;
    expect(personalizationMode()).toBe("format_only");
    expect(smsEnabled()).toBe(false);
  });

  it("read NEXT_PUBLIC_* values", () => {
    process.env.NEXT_PUBLIC_PERSONALIZATION_MODE = "goal_aware";
    process.env.NEXT_PUBLIC_SMS_ENABLED = "true";
    expect(personalizationMode()).toBe("goal_aware");
    expect(smsEnabled()).toBe(true);
  });
});

describe("filing changes visibility (Story 8.2, QA S2)", () => {
  const saved = { ...process.env };
  afterEach(() => {
    process.env = { ...saved };
  });

  it("is off for everyone by default", () => {
    delete process.env.FILING_CHANGES_ENABLED;
    delete process.env.FILING_CHANGES_FOUNDER_PREVIEW;
    process.env.ADMIN_EMAILS = "founder@example.com";
    expect(filingChangesVisibleTo("founder@example.com")).toBe(false);
    expect(filingChangesVisibleTo("reader@example.com")).toBe(false);
  });

  it("with only the founder preview, is on for ADMIN_EMAILS only", () => {
    delete process.env.FILING_CHANGES_ENABLED;
    process.env.FILING_CHANGES_FOUNDER_PREVIEW = "true";
    process.env.ADMIN_EMAILS = " Founder@Example.com , other@x.y";
    expect(filingChangesVisibleTo("founder@example.com")).toBe(true);
    expect(filingChangesVisibleTo("reader@example.com")).toBe(false);
    expect(filingChangesVisibleTo(undefined)).toBe(false);
  });

  it("is on for everyone once enabled", () => {
    process.env.FILING_CHANGES_ENABLED = "true";
    expect(filingChangesVisibleTo("reader@example.com")).toBe(true);
  });

  it("matches admin emails exactly, ignoring case and spaces", () => {
    expect(isAdminEmail("a@b.c", "x@y.z, A@B.C")).toBe(true);
    expect(isAdminEmail("a@b.co", "a@b.c")).toBe(false);
    expect(isAdminEmail("", "")).toBe(false);
  });
});

describe("glossary visibility (Story 11.2, PRD F30)", () => {
  const saved = { ...process.env };
  afterEach(() => {
    process.env = { ...saved };
  });

  it("is off for everyone by default", () => {
    delete process.env.GLOSSARY_ENABLED;
    delete process.env.GLOSSARY_FOUNDER_PREVIEW;
    process.env.ADMIN_EMAILS = "founder@example.com";
    expect(glossaryVisibleTo("founder@example.com", true)).toBe(false);
    expect(glossaryVisibleTo("reader@example.com", true)).toBe(false);
  });

  it("with only the founder preview, is on for ADMIN_EMAILS only", () => {
    delete process.env.GLOSSARY_ENABLED;
    process.env.GLOSSARY_FOUNDER_PREVIEW = "true";
    process.env.ADMIN_EMAILS = "Founder@Example.com";
    // The founder reviews pending text, so the preview ignores the approval flag.
    expect(glossaryVisibleTo("founder@example.com", false)).toBe(true);
    expect(glossaryVisibleTo("reader@example.com", false)).toBe(false);
    expect(glossaryVisibleTo(null, true)).toBe(false);
  });

  it("is on for everyone once enabled", () => {
    process.env.GLOSSARY_ENABLED = "true";
    expect(glossaryVisibleTo("reader@example.com", true)).toBe(true);
  });

  it("shows nothing to everyone until the founder approves the glossary (QA M1)", () => {
    process.env.GLOSSARY_ENABLED = "true";
    delete process.env.GLOSSARY_FOUNDER_PREVIEW;
    process.env.ADMIN_EMAILS = "founder@example.com";
    expect(glossaryVisibleTo("reader@example.com", false)).toBe(false);
    expect(glossaryVisibleTo("founder@example.com", false)).toBe(false);
  });
});
