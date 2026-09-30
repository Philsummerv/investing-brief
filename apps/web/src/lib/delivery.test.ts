import { describe, expect, it } from "vitest";
import {
  defaultDeliveryTime,
  deliverySchema,
  deliveryTimeOptions,
  isAllowedDeliveryTime,
  normalizePhone,
  showNumberOptedOutNotice,
  smsConsentRequired,
  toHHMM,
} from "@/lib/delivery";
import { localDate, localTime, timezoneLabel } from "@/lib/dates";
import { maskEmail } from "@/lib/mask";
import { parseBriefContent, safeUrl, significanceLabel } from "@/lib/brief";

describe("normalizePhone", () => {
  it.each([
    ["(415) 555-0123", "+14155550123"],
    ["415.555.0123", "+14155550123"],
    ["1 415 555 0123", "+14155550123"],
    ["+44 20 7946 0958", "+442079460958"],
    ["555-0123", null],
    ["", null],
    ["+0123456789", null],
  ])("%s -> %s", (input, expected) => {
    expect(normalizePhone(input)).toBe(expected);
  });
});

describe("deliverySchema", () => {
  const base = {
    delivery_channel: "email" as const,
    delivery_time: "07:00",
    timezone: "America/Chicago",
    weekend_recap: false,
    phone_e164: null,
    sms_consent: false,
  };

  it("accepts email delivery without a phone", () => {
    expect(deliverySchema.safeParse(base).success).toBe(true);
  });

  it("requires a phone for SMS", () => {
    expect(deliverySchema.safeParse({ ...base, delivery_channel: "sms" }).success).toBe(false);
    expect(
      deliverySchema.safeParse({ ...base, delivery_channel: "both", delivery_time: "08:00", phone_e164: "+14155550123" })
        .success,
    ).toBe(true);
  });

  it("rejects non-quarter-hour times and unknown timezones", () => {
    expect(deliverySchema.safeParse({ ...base, delivery_time: "07:10" }).success).toBe(false);
    expect(deliverySchema.safeParse({ ...base, timezone: "Mars/Olympus" }).success).toBe(false);
  });
});

describe("delivery times", () => {
  it("defaults to 07:00 for email and 08:00 once SMS is involved", () => {
    expect(defaultDeliveryTime("email")).toBe("07:00");
    expect(defaultDeliveryTime("sms")).toBe("08:00");
    expect(defaultDeliveryTime("both")).toBe("08:00");
  });

  it("allows email 07:00-21:00 and SMS 08:00-20:45, inclusive", () => {
    expect(isAllowedDeliveryTime("email", "06:45")).toBe(false);
    expect(isAllowedDeliveryTime("email", "07:00")).toBe(true);
    expect(isAllowedDeliveryTime("email", "21:00")).toBe(true);
    expect(isAllowedDeliveryTime("email", "21:15")).toBe(false);
    expect(isAllowedDeliveryTime("sms", "07:45")).toBe(false);
    expect(isAllowedDeliveryTime("both", "08:00")).toBe(true);
    expect(isAllowedDeliveryTime("sms", "20:45")).toBe(true);
    expect(isAllowedDeliveryTime("sms", "21:00")).toBe(false);
    expect(isAllowedDeliveryTime("both", "21:00")).toBe(false);
  });

  it("offers quarter-hour options inside the window", () => {
    const email = deliveryTimeOptions("email");
    expect(email[0]).toBe("07:00");
    expect(email.at(-1)).toBe("21:00");
    expect(email).toHaveLength(14 * 4 + 1);
    const sms = deliveryTimeOptions("sms");
    expect(sms[0]).toBe("08:00");
    expect(sms.at(-1)).toBe("20:45");
    expect(sms).toHaveLength(13 * 4);
  });

  it("enforces the window in the server schema for every channel", () => {
    const sms = {
      delivery_channel: "sms" as const,
      delivery_time: "07:00",
      timezone: "America/New_York",
      weekend_recap: false,
      phone_e164: "+14155550123",
      sms_consent: true,
    };
    expect(deliverySchema.safeParse(sms).success).toBe(false);
    expect(deliverySchema.safeParse({ ...sms, delivery_time: "08:00" }).success).toBe(true);
    expect(deliverySchema.safeParse({ ...sms, delivery_time: "20:45" }).success).toBe(true);
    expect(deliverySchema.safeParse({ ...sms, delivery_time: "21:00" }).success).toBe(false);

    const email = { ...sms, delivery_channel: "email" as const, phone_e164: null, sms_consent: false };
    expect(deliverySchema.safeParse({ ...email, delivery_time: "05:00" }).success).toBe(false);
    expect(deliverySchema.safeParse({ ...email, delivery_time: "06:45" }).success).toBe(false);
    expect(deliverySchema.safeParse({ ...email, delivery_time: "07:00" }).success).toBe(true);
    expect(deliverySchema.safeParse({ ...email, delivery_time: "21:00" }).success).toBe(true);
    expect(deliverySchema.safeParse({ ...email, delivery_time: "21:30" }).success).toBe(false);
  });
});

describe("smsConsentRequired", () => {
  const current = {
    delivery_channel: "sms" as const,
    phone_e164: "+14155550123",
    sms_opted_out: false,
    has_sms_consent: true,
  };

  it("is not required for email-only", () => {
    expect(smsConsentRequired({ delivery_channel: "email", phone_e164: null }, null)).toBe(false);
  });

  it("is required on first opt-in, number change, or after opting out", () => {
    const next = { delivery_channel: "sms" as const, phone_e164: "+14155550123" };
    expect(smsConsentRequired(next, null)).toBe(true);
    expect(smsConsentRequired(next, current)).toBe(false);
    expect(smsConsentRequired({ ...next, phone_e164: "+14155550199" }, current)).toBe(true);
    expect(smsConsentRequired(next, { ...current, sms_opted_out: true })).toBe(true);
    expect(smsConsentRequired(next, { ...current, delivery_channel: "email" })).toBe(true);
    expect(smsConsentRequired(next, { ...current, has_sms_consent: false })).toBe(true);
  });

  it("is required again when the saved number was opted out by a STOP (SMS-001)", () => {
    const next = { delivery_channel: "sms" as const, phone_e164: "+14155550123" };
    expect(smsConsentRequired(next, { ...current, number_opted_out: true })).toBe(true);
    expect(smsConsentRequired(next, { ...current, number_opted_out: false })).toBe(false);
    // Email only: no SMS consent is ever required.
    expect(smsConsentRequired({ ...next, delivery_channel: "email" }, { ...current, number_opted_out: true })).toBe(
      false,
    );
  });
});

describe("showNumberOptedOutNotice", () => {
  const current = {
    delivery_channel: "sms" as const,
    phone_e164: "+14155550123",
    sms_opted_out: false,
    has_sms_consent: true,
    number_opted_out: true,
  };
  const next = { delivery_channel: "both" as const, phone_e164: "+14155550123" };

  it("shows the notice only for the saved number when it is reported opted out", () => {
    expect(showNumberOptedOutNotice(next, current)).toBe(true);
    expect(showNumberOptedOutNotice({ ...next, phone_e164: "+14155550199" }, current)).toBe(false);
    expect(showNumberOptedOutNotice(next, { ...current, number_opted_out: false })).toBe(false);
    expect(showNumberOptedOutNotice(next, null)).toBe(false);
    expect(showNumberOptedOutNotice({ ...next, delivery_channel: "email" }, current)).toBe(false);
    expect(showNumberOptedOutNotice({ ...next, phone_e164: null }, { ...current, phone_e164: null })).toBe(false);
  });
});

describe("misc helpers", () => {
  it("formats Postgres time", () => {
    expect(toHHMM("07:30:00")).toBe("07:30");
    expect(toHHMM(null)).toBe("07:00");
  });

  it("computes the local calendar date", () => {
    const now = new Date("2026-09-16T02:30:00Z");
    expect(localDate("America/Los_Angeles", now)).toBe("2026-09-15");
    expect(localDate("UTC", now)).toBe("2026-09-16");
    expect(localDate("Not/AZone", now)).toBe("2026-09-15");
  });

  it("computes local wall-clock time and a short zone label", () => {
    const now = new Date("2026-09-16T13:05:00Z");
    expect(localTime("America/New_York", now)).toBe("09:05");
    expect(localTime("America/Los_Angeles", now)).toBe("06:05");
    expect(localTime("Not/AZone", now)).toBe("09:05");
    expect(timezoneLabel("America/New_York", now)).toBe("ET");
    expect(timezoneLabel("America/Los_Angeles", now)).toBe("PT");
  });

  it("uses neutral significance labels", () => {
    expect([0, 1, 2, 3, 4, 5].map(significanceLabel)).toEqual([
      null,
      "Minor",
      "Minor",
      "Notable",
      "Significant",
      "Significant",
    ]);
  });

  it("masks email addresses", () => {
    expect(maskEmail("jane.doe@example.com")).toBe("j•••@example.com");
    expect(maskEmail(null)).toBe("your email address");
    expect(maskEmail("bad")).toBe("your email address");
  });

  it("only allows http(s) links", () => {
    expect(safeUrl("https://www.sec.gov/x")).toBe("https://www.sec.gov/x");
    expect(safeUrl("javascript:alert(1)")).toBeNull();
    expect(safeUrl("not a url")).toBeNull();
  });

  const storedBrief = {
    title: "Your brief",
    intro: "Hi",
    market: { summary: "Calm", source_urls: ["https://apnews.com"] },
    // Composer order (goal_aware: materiality × weight): Z first.
    items: [
      { symbol: "Z", headline: "big position", body: "", relevance_to_goals: "Your income goal", materiality: 2, source_urls: [] },
      { symbol: "B", headline: "high", body: "", relevance_to_goals: "", materiality: 4, source_urls: "bad" },
      { symbol: "A", headline: "high too", body: "", materiality: 4, source_urls: [] },
    ],
    quiet_holdings: ["VTI"],
    upcoming: [],
    learning_note: null,
  };

  it("returns null for a non-brief items column", () => {
    expect(parseBriefContent([], "format_only")).toBeNull();
    expect(parseBriefContent(null, "goal_aware")).toBeNull();
  });

  it("format_only: orders by materiality then symbol and blanks relevance_to_goals", () => {
    const brief = parseBriefContent(storedBrief, "format_only");
    expect(brief?.items.map((i) => i.symbol)).toEqual(["A", "B", "Z"]);
    expect(brief?.items.every((i) => i.relevance_to_goals === "")).toBe(true);
    expect(brief?.items.find((i) => i.symbol === "B")?.source_urls).toEqual([]);
  });

  it("goal_aware: keeps the composer's order and tolerates a missing relevance_to_goals", () => {
    const brief = parseBriefContent(storedBrief, "goal_aware");
    expect(brief?.items.map((i) => i.symbol)).toEqual(["Z", "B", "A"]);
    expect(brief?.items[0].relevance_to_goals).toBe("Your income goal");
    expect(brief?.items[2].relevance_to_goals).toBe("");
  });
});
