import { describe, expect, it } from "vitest";
import nextConfig from "../../next.config";

// Security review 2026-10-05: every route sends the anti-framing, no-sniff, referrer and permissions headers.

describe("security headers", () => {
  it("apply to every route", async () => {
    const rules = (await nextConfig.headers?.()) ?? [];
    const all = rules.find((rule) => rule.source === "/:path*");
    const headers = Object.fromEntries((all?.headers ?? []).map(({ key, value }) => [key, value]));
    expect(headers).toEqual({
      "Content-Security-Policy": "frame-ancestors 'none'",
      "X-Frame-Options": "DENY",
      "X-Content-Type-Options": "nosniff",
      "Referrer-Policy": "strict-origin-when-cross-origin",
      "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    });
  });
});
