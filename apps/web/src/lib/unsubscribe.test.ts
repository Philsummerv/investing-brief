import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { signToken, verifyToken } from "@/lib/unsubscribe-token";
import {
  oneClickUnsubscribeUrl,
  signUnsubscribeToken,
  unsubscribeUrl,
  verifyUnsubscribeToken,
} from "@/lib/unsubscribe";
import { parseUnsubscribeRequest } from "@/lib/unsubscribe-request";

const USER_ID = "3f1c2b9a-6d4e-4f8a-9b7c-1a2b3c4d5e6f";
const SECRET = "test-secret";
// Cross-checked with Python: base64.urlsafe_b64encode(uid) + "." + hmac.new(secret, uid, sha256).hexdigest()
const EXPECTED =
  "M2YxYzJiOWEtNmQ0ZS00ZjhhLTliN2MtMWEyYjNjNGQ1ZTZm.96fa61381f1bb3a9df28f52c686a795f320b5d56c9c9d937f1d90eda1609014d";

describe("unsubscribe token", () => {
  it("matches the contract format and a known vector", () => {
    expect(signToken(USER_ID, SECRET)).toBe(EXPECTED);
  });

  it("uses unpadded base64url, matching the research service", () => {
    expect(signToken(USER_ID, SECRET).split(".")[0]).not.toContain("=");
  });

  it("round-trips", () => {
    expect(verifyToken(signToken(USER_ID, SECRET), SECRET)).toBe(USER_ID);
  });

  it("accepts an uppercase hex signature", () => {
    const [encoded, sig] = EXPECTED.split(".");
    expect(verifyToken(`${encoded}.${sig.toUpperCase()}`, SECRET)).toBe(USER_ID);
  });

  it("rejects a token signed with another secret", () => {
    expect(verifyToken(signToken(USER_ID, "other"), SECRET)).toBeNull();
  });

  it("rejects a tampered user id", () => {
    const other = "00000000-0000-4000-8000-000000000000";
    const [, sig] = EXPECTED.split(".");
    const forged = `${Buffer.from(other).toString("base64url")}.${sig}`;
    expect(verifyToken(forged, SECRET)).toBeNull();
  });

  it.each([
    ["missing", undefined],
    ["empty", ""],
    ["no dot", "abc"],
    ["two dots", `${EXPECTED}.x`],
    ["short signature", EXPECTED.slice(0, -2)],
    ["non-hex signature", `${EXPECTED.slice(0, -1)}z`],
    ["non-uuid payload", signToken("not-a-uuid", SECRET)],
  ])("rejects %s", (_label, token) => {
    expect(verifyToken(token, SECRET)).toBeNull();
  });

  it("rejects everything when the secret is empty", () => {
    expect(verifyToken(EXPECTED, "")).toBeNull();
    expect(() => signToken(USER_ID, "")).toThrow();
  });
});

describe("parseUnsubscribeRequest (POST /api/unsubscribe)", () => {
  const url = (qs = "") => new URL(`https://app.example.com/api/unsubscribe${qs}`);
  const FORM = "application/x-www-form-urlencoded";

  it("reads the token from the confirmation page form field", () => {
    expect(parseUnsubscribeRequest(url(), FORM, `token=${EXPECTED}`)).toEqual({ token: EXPECTED, oneClick: false });
  });

  it("handles RFC 8058 one-click: body List-Unsubscribe=One-Click, token in the query string", () => {
    expect(parseUnsubscribeRequest(url(`?token=${EXPECTED}`), FORM, "List-Unsubscribe=One-Click")).toEqual({
      token: EXPECTED,
      oneClick: true,
    });
    expect(
      parseUnsubscribeRequest(url(`?token=${EXPECTED}`), `${FORM}; charset=utf-8`, "List-Unsubscribe=One-Click").oneClick,
    ).toBe(true);
    expect(parseUnsubscribeRequest(url(`?token=${EXPECTED}`), null, "List-Unsubscribe=One-Click").oneClick).toBe(true);
  });

  it("prefers the form field over the query string", () => {
    expect(parseUnsubscribeRequest(url("?token=from-query"), FORM, "token=from-form").token).toBe("from-form");
  });

  it("returns a null token when none is given", () => {
    expect(parseUnsubscribeRequest(url(), FORM, "")).toEqual({ token: null, oneClick: false });
    expect(parseUnsubscribeRequest(url(), "application/json", '{"token":"x"}')).toEqual({ token: null, oneClick: false });
  });
});

describe("signUnsubscribeToken (env-backed helper)", () => {
  const saved = { ...process.env };
  beforeEach(() => {
    process.env.UNSUBSCRIBE_SIGNING_SECRET = SECRET;
    process.env.APP_BASE_URL = "https://app.example.com/";
  });
  afterEach(() => {
    process.env = { ...saved };
  });

  it("signs with UNSUBSCRIBE_SIGNING_SECRET", () => {
    expect(signUnsubscribeToken(USER_ID)).toBe(EXPECTED);
    expect(verifyUnsubscribeToken(EXPECTED)).toBe(USER_ID);
  });

  it("builds the footer link (GET confirmation page) and the one-click List-Unsubscribe URL", () => {
    expect(unsubscribeUrl(USER_ID)).toBe(`https://app.example.com/unsubscribe?token=${EXPECTED}`);
    expect(oneClickUnsubscribeUrl(USER_ID)).toBe(`https://app.example.com/api/unsubscribe?token=${EXPECTED}`);
  });

  it("throws without a secret", () => {
    delete process.env.UNSUBSCRIBE_SIGNING_SECRET;
    expect(() => signUnsubscribeToken(USER_ID)).toThrow(/UNSUBSCRIBE_SIGNING_SECRET/);
  });
});
