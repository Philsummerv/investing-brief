import { describe, expect, it } from "vitest";
import { LINK_ERROR_MESSAGES, RESET_PASSWORD_PATH, linkErrorKind, parseLinkErrorKind } from "@/lib/auth-copy";

// Security review 2026-10-05: a used reset link says so and offers a new one; a used signup link suggests logging in.

describe("failed email links", () => {
  it("tell reset links from signup links", () => {
    expect(linkErrorKind("recovery", "/onboarding/holdings")).toBe("reset");
    expect(linkErrorKind(null, RESET_PASSWORD_PATH)).toBe("reset"); // PKCE reset link: no type, but the reset page
    expect(linkErrorKind("signup", "/onboarding/holdings")).toBe("signup");
    expect(linkErrorKind("email", "/onboarding/holdings")).toBe("signup");
    expect(linkErrorKind(null, "/onboarding/holdings")).toBe("other");
  });

  it("only accept known kinds from the URL", () => {
    expect(parseLinkErrorKind("reset")).toBe("reset");
    expect(parseLinkErrorKind("signup")).toBe("signup");
    for (const bad of [undefined, "", "admin", ["reset"]]) expect(parseLinkErrorKind(bad)).toBe("other");
  });

  it("say the link was already used or expired", () => {
    for (const text of Object.values(LINK_ERROR_MESSAGES)) expect(text).toMatch(/already been used or has expired/);
    expect(LINK_ERROR_MESSAGES.signup).toMatch(/log in/);
  });
});
