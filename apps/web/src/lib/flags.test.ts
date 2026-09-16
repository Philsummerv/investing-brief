import { afterEach, describe, expect, it } from "vitest";
import { parseBooleanFlag, parsePersonalizationMode, personalizationMode, smsEnabled } from "@/lib/flags";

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
