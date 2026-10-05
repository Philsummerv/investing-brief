import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  RECOVERY_WINDOW_SECONDS,
  isRecoverySession,
  recoverySecret,
  recentRecoveryAmr,
  recoveryToken,
  sessionIdFromAccessToken,
  verifyRecoveryToken,
} from "@/lib/recovery";

// QA L1: only a session from a password-reset link may set a new password without the current one.

const NOW = 1_800_000_000;
const KEY = "test-secret";

beforeEach(() => vi.stubEnv("UNSUBSCRIBE_SIGNING_SECRET", KEY));
afterEach(() => vi.unstubAllEnvs());

describe("recovery secret", () => {
  it("prefers PASSWORD_RECOVERY_SECRET and falls back to UNSUBSCRIBE_SIGNING_SECRET", () => {
    expect(recoverySecret()).toBe(KEY);
    vi.stubEnv("PASSWORD_RECOVERY_SECRET", "dedicated");
    expect(recoverySecret()).toBe("dedicated");
    vi.stubEnv("PASSWORD_RECOVERY_SECRET", "");
    vi.stubEnv("UNSUBSCRIBE_SIGNING_SECRET", "");
    expect(recoverySecret()).toBeNull();
  });
});

describe("recovery cookie", () => {
  it("verifies only for the same session, before it expires, with the server key", () => {
    const token = recoveryToken("session-a", NOW, KEY);
    expect(verifyRecoveryToken(token, "session-a", NOW + 60, KEY)).toBe(true);
    expect(verifyRecoveryToken(token, "session-b", NOW + 60, KEY)).toBe(false); // can't move to another session
    expect(verifyRecoveryToken(token, "session-a", NOW + RECOVERY_WINDOW_SECONDS + 1, KEY)).toBe(false); // expired
    expect(verifyRecoveryToken(token, "session-a", NOW + 60, "other-key")).toBe(false);
    expect(verifyRecoveryToken(token, "session-a", NOW + 60, null)).toBe(false);
  });

  it("rejects forged or malformed values", () => {
    const [exp] = recoveryToken("session-a", NOW, KEY).split(".");
    expect(verifyRecoveryToken(`${exp}.${"0".repeat(64)}`, "session-a", NOW, KEY)).toBe(false);
    expect(verifyRecoveryToken(`${Number(exp) + 999999}.${"ab".repeat(32)}`, "session-a", NOW, KEY)).toBe(false);
    for (const bad of ["", "1", "abc.def", undefined]) expect(verifyRecoveryToken(bad, "session-a", NOW, KEY)).toBe(false);
  });
});

describe("recovery session", () => {
  it("accepts a recent Supabase recovery sign-in", () => {
    expect(recentRecoveryAmr({ amr: [{ method: "recovery", timestamp: NOW - 120 }] }, NOW)).toBe(true);
    expect(recentRecoveryAmr({ amr: [{ method: "recovery", timestamp: NOW - RECOVERY_WINDOW_SECONDS - 1 }] }, NOW)).toBe(false);
    expect(recentRecoveryAmr({ amr: [{ method: "password", timestamp: NOW }] }, NOW)).toBe(false);
    expect(recentRecoveryAmr(null, NOW)).toBe(false);
  });

  it("accepts the signed cookie for the current session, and nothing else", () => {
    const cookie = recoveryToken("session-a", NOW, KEY);
    expect(isRecoverySession({ session_id: "session-a" }, cookie, NOW)).toBe(true);
    expect(isRecoverySession({ session_id: "session-b" }, cookie, NOW)).toBe(false);
    expect(isRecoverySession({ session_id: "session-a" }, undefined, NOW)).toBe(false);
    expect(isRecoverySession({ session_id: "session-a", amr: [{ method: "password", timestamp: NOW }] }, "1.2", NOW)).toBe(
      false,
    );
  });

  it("reads the session id from an access token", () => {
    const payload = Buffer.from(JSON.stringify({ sub: "u1", session_id: "session-a" })).toString("base64url");
    expect(sessionIdFromAccessToken(`h.${payload}.s`)).toBe("session-a");
    expect(sessionIdFromAccessToken("not-a-jwt")).toBeNull();
    expect(sessionIdFromAccessToken(undefined)).toBeNull();
  });
});
