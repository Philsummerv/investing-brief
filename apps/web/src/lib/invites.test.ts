import { createHash } from "node:crypto";
import { describe, expect, it } from "vitest";
import {
  hashInviteToken,
  inviteProblem,
  inviteTokenFromInput,
  normalizeInviteToken,
  parseBetaMaxUsers,
} from "@/lib/invites";

const TOKEN = "a".repeat(32) + "0123456789abcdef0123456789abcdef";
const now = new Date("2026-09-16T12:00:00Z");
const open = {
  email: null,
  expires_at: "2026-09-30T12:00:00Z",
  accepted_at: null,
  revoked_at: null,
};

describe("hashInviteToken", () => {
  it("is hex sha256 of the utf8 token (matches the SQL encode(sha256(convert_to(token,'UTF8')),'hex'))", () => {
    expect(hashInviteToken(TOKEN)).toBe(createHash("sha256").update(Buffer.from(TOKEN, "utf8")).digest("hex"));
    expect(hashInviteToken(TOKEN)).toMatch(/^[0-9a-f]{64}$/);
  });
});

describe("normalizeInviteToken", () => {
  it("accepts 64 hex characters, trimmed and lower-cased", () => {
    expect(normalizeInviteToken(` ${TOKEN.toUpperCase()} `)).toBe(TOKEN);
  });

  it.each([undefined, null, "", "abc", "g".repeat(64), `${TOKEN}0`])("rejects %s", (raw) => {
    expect(normalizeInviteToken(raw)).toBeNull();
  });
});

describe("inviteTokenFromInput", () => {
  it("accepts the bare code or a whole pasted invite link", () => {
    expect(inviteTokenFromInput(` ${TOKEN} `)).toBe(TOKEN);
    expect(inviteTokenFromInput(`https://investing-brief.vercel.app/signup?invite=${TOKEN.toUpperCase()}`)).toBe(TOKEN);
    expect(inviteTokenFromInput(`https://x.test/signup?a=1&invite=${TOKEN}&b=2`)).toBe(TOKEN);
  });

  it.each([undefined, "", "https://x.test/signup?invite=", `https://x.test/signup?invite=${TOKEN}0`])(
    "rejects %s",
    (raw) => {
      expect(inviteTokenFromInput(raw)).toBeNull();
    },
  );
});

describe("inviteProblem", () => {
  it("passes an open, unexpired invite", () => {
    expect(inviteProblem(open, "me@example.com", now)).toBeNull();
  });

  it("reports each failure reason", () => {
    expect(inviteProblem(null, "me@example.com", now)).toBe("not_found");
    expect(inviteProblem({ ...open, revoked_at: "2026-09-15T00:00:00Z" }, "me@example.com", now)).toBe("revoked");
    expect(inviteProblem({ ...open, accepted_at: "2026-09-15T00:00:00Z" }, "me@example.com", now)).toBe("used");
    expect(inviteProblem({ ...open, expires_at: "2026-09-16T12:00:00Z" }, "me@example.com", now)).toBe("expired");
  });

  it("honors the optional email binding case-insensitively", () => {
    const bound = { ...open, email: "me@example.com" };
    expect(inviteProblem(bound, " Me@Example.com ", now)).toBeNull();
    expect(inviteProblem(bound, "other@example.com", now)).toBe("email_mismatch");
  });
});

describe("parseBetaMaxUsers", () => {
  it("defaults to 25", () => {
    expect(parseBetaMaxUsers(undefined)).toBe(25);
    expect(parseBetaMaxUsers("abc")).toBe(25);
    expect(parseBetaMaxUsers("0")).toBe(25);
    expect(parseBetaMaxUsers("40")).toBe(40);
  });
});
