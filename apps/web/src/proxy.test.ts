import { describe, expect, it } from "vitest";
import { config } from "@/proxy";

// The matcher is a regex over the pathname; check which routes get the session-refresh proxy.
const matcher = new RegExp(`^${config.matcher[0]}$`);

describe("proxy matcher", () => {
  it.each(["/", "/dashboard", "/briefs/2026-09-16", "/login", "/signup", "/api/chat", "/settings", "/unsubscribe-help", "/rates"])(
    "runs on %s",
    (path) => {
      expect(matcher.test(path)).toBe(true);
    },
  );

  it.each([
    "/unsubscribe",
    "/unsubscribed",
    "/api/unsubscribe",
    "/r/eyJ2IjoxfQ.abc",
    "/_next/static/chunk.js",
    "/favicon.ico",
    "/logo.png",
  ])("skips %s", (path) => {
    expect(matcher.test(path)).toBe(false);
  });
});
