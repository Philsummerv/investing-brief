import { describe, expect, it } from "vitest";
import { safeNextPath } from "@/lib/request";

// QA S1: no open redirect through `next` (login, /auth/confirm).

describe("safeNextPath", () => {
  it.each([
    "/\t/evil.com",
    "/\n//evil.com",
    "/%09/evil.com",
    "/%0a//evil.com",
    "//evil.com",
    "/\\evil.com",
    "/%5cevil.com",
    "/%2f/evil.com",
    "https://evil.com",
    "/.//evil.com",
    "/a/..//evil.com",
    "/%2e%2e//evil.com",
    "/././/evil.com",
    "evil.com",
    "javascript:alert(1)",
    "",
    "/%E0%A4%A",
  ])("rejects %j", (next) => {
    expect(safeNextPath(next)).toBe("/dashboard");
  });

  it("rejects non-strings and honours the fallback", () => {
    expect(safeNextPath(undefined)).toBe("/dashboard");
    expect(safeNextPath(42, "/onboarding/holdings")).toBe("/onboarding/holdings");
  });

  it.each([
    ["/dashboard", "/dashboard"],
    ["/briefs/2026-10-05", "/briefs/2026-10-05"],
    ["/account/reset-password", "/account/reset-password"],
    ["/settings#email", "/settings#email"],
    ["/briefs?from=2026-09-01&to=2026-10-01", "/briefs?from=2026-09-01&to=2026-10-01"],
    ["/a/../dashboard", "/dashboard"],
  ])("keeps the same-origin path %j", (next, want) => {
    expect(safeNextPath(next)).toBe(want);
  });
});
