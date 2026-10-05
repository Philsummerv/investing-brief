import { beforeEach, describe, expect, it, vi } from "vitest";
import { requestPasswordReset, updatePassword } from "@/app/(auth)/actions";
import { PASSWORD_UPDATED_PATH, RESET_PASSWORD_PATH, RESET_SENT, resetRedirectUrl } from "@/lib/auth-copy";
import { RECOVERY_COOKIE, recoveryToken } from "@/lib/recovery";
import { isProtectedPath } from "@/lib/supabase/proxy";
import { createClient } from "@/lib/supabase/server";

// Story 2.1 AC2 (+ QA L1, L2): "Forgot password?", "Set a new password" from the reset email, and "Change password"
// from Settings. Supabase, next/headers cookies and next/navigation are mocked.

vi.mock("@/lib/supabase/server", () => ({ createClient: vi.fn() }));
vi.mock("next/navigation", () => ({
  redirect: vi.fn((url: string) => {
    throw new Error(`REDIRECT:${url}`);
  }),
}));
const { cookieJar, cookieStore } = vi.hoisted(() => {
  const jar = new Map<string, string>();
  return {
    cookieJar: jar,
    cookieStore: {
      get: vi.fn((name: string) => (jar.has(name) ? { name, value: jar.get(name)! } : undefined)),
      delete: vi.fn(),
    },
  };
});
vi.mock("next/headers", () => ({ cookies: vi.fn(async () => cookieStore), headers: vi.fn(async () => new Headers()) }));

const auth = {
  resetPasswordForEmail: vi.fn(),
  getUser: vi.fn(),
  getClaims: vi.fn(),
  signInWithPassword: vi.fn(),
  updateUser: vi.fn(),
  signOut: vi.fn(),
};

function form(fields: Record<string, string>) {
  const fd = new FormData();
  for (const [k, v] of Object.entries(fields)) fd.set(k, v);
  return fd;
}

const NEW = { password: "correct horse", confirm: "correct horse" };

beforeEach(() => {
  vi.clearAllMocks();
  cookieJar.clear();
  vi.stubEnv("APP_BASE_URL", "https://app.example.com/");
  vi.stubEnv("UNSUBSCRIBE_SIGNING_SECRET", "test-secret");
  vi.spyOn(console, "error").mockImplementation(() => {});
  vi.mocked(createClient).mockResolvedValue({ auth } as unknown as Awaited<ReturnType<typeof createClient>>);
  auth.resetPasswordForEmail.mockResolvedValue({ data: {}, error: null });
  auth.getUser.mockResolvedValue({ data: { user: { id: "u1", email: "pat@example.com" } }, error: null });
  // A normal (password) session unless a test says otherwise.
  auth.getClaims.mockResolvedValue({
    data: { claims: { session_id: "session-a", amr: [{ method: "password", timestamp: Math.floor(Date.now() / 1000) }] } },
    error: null,
  });
  auth.signInWithPassword.mockResolvedValue({ data: {}, error: null });
  auth.updateUser.mockResolvedValue({ data: {}, error: null });
  auth.signOut.mockResolvedValue({ error: null });
});

describe("forgot password", () => {
  it("sends the reset link through /auth/confirm to the set-password page", async () => {
    const state = await requestPasswordReset(undefined, form({ email: "Pat@Example.com" }));
    expect(auth.resetPasswordForEmail).toHaveBeenCalledWith("pat@example.com", {
      redirectTo: "https://app.example.com/auth/confirm?next=/account/reset-password",
    });
    expect(state).toEqual({ message: RESET_SENT, email: "pat@example.com" });
  });

  it("never reveals whether the address has an account (errors get the same answer)", async () => {
    auth.resetPasswordForEmail.mockResolvedValue({ data: null, error: { message: "User not found" } });
    const state = await requestPasswordReset(undefined, form({ email: "nobody@example.com" }));
    expect(state?.message).toBe(RESET_SENT);
    expect(state?.error).toBeUndefined();
    expect(RESET_SENT).toMatch(/^If an account exists/);
  });

  it("rejects a malformed address without calling Supabase", async () => {
    const state = await requestPasswordReset(undefined, form({ email: "not-an-email" }));
    expect(state?.error).toBe("Enter a valid email address");
    expect(auth.resetPasswordForEmail).not.toHaveBeenCalled();
  });
});

describe("set a new password from the reset email (recovery session)", () => {
  it("needs no current password when Supabase reports a recent recovery sign-in", async () => {
    auth.getClaims.mockResolvedValue({
      data: { claims: { session_id: "session-a", amr: [{ method: "recovery", timestamp: Math.floor(Date.now() / 1000) - 60 }] } },
      error: null,
    });
    await expect(updatePassword(undefined, form(NEW))).rejects.toThrow(`REDIRECT:${PASSWORD_UPDATED_PATH}`);
    expect(auth.signInWithPassword).not.toHaveBeenCalled();
    expect(auth.updateUser).toHaveBeenCalledWith({ password: "correct horse" });
  });

  it("needs no current password with the signed recovery cookie for this session, and clears it after", async () => {
    cookieJar.set(RECOVERY_COOKIE, recoveryToken("session-a", Math.floor(Date.now() / 1000), "test-secret"));
    await expect(updatePassword(undefined, form(NEW))).rejects.toThrow(`REDIRECT:${PASSWORD_UPDATED_PATH}`);
    expect(auth.signInWithPassword).not.toHaveBeenCalled();
    expect(cookieStore.delete).toHaveBeenCalledWith({ name: RECOVERY_COOKIE, path: "/account" });
  });

  it("ignores a recovery cookie made for another session", async () => {
    cookieJar.set(RECOVERY_COOKIE, recoveryToken("session-z", Math.floor(Date.now() / 1000), "test-secret"));
    const state = await updatePassword(undefined, form(NEW));
    expect(state?.fieldErrors?.current).toBe("Enter your current password.");
    expect(auth.updateUser).not.toHaveBeenCalled();
  });
});

describe("change password from Settings (normal session)", () => {
  it("checks the current password first, then updates and ends other sessions", async () => {
    await expect(updatePassword(undefined, form({ ...NEW, current: "old secret" }))).rejects.toThrow(
      `REDIRECT:${PASSWORD_UPDATED_PATH}`,
    );
    expect(auth.signInWithPassword).toHaveBeenCalledWith({ email: "pat@example.com", password: "old secret" });
    expect(auth.updateUser).toHaveBeenCalledWith({ password: "correct horse" });
    expect(auth.signOut).toHaveBeenCalledWith({ scope: "others" }); // QA L2
  });

  it("asks for the current password and rejects a wrong one", async () => {
    expect((await updatePassword(undefined, form(NEW)))?.fieldErrors?.current).toBe("Enter your current password.");
    auth.signInWithPassword.mockResolvedValue({ data: null, error: { message: "Invalid login credentials" } });
    const wrong = await updatePassword(undefined, form({ ...NEW, current: "guess" }));
    expect(wrong?.fieldErrors?.current).toBe("That isn't your current password.");
    expect(auth.updateUser).not.toHaveBeenCalled();
    expect(auth.signOut).not.toHaveBeenCalled();
  });
});

describe("rules shared by both paths", () => {
  it("enforces the signup length rule and a matching confirmation", async () => {
    const short = await updatePassword(undefined, form({ password: "short", confirm: "short" }));
    expect(short?.fieldErrors?.password).toBe("Password must be at least 8 characters");
    const mismatch = await updatePassword(undefined, form({ password: "long enough 1", confirm: "long enough 2" }));
    expect(mismatch?.fieldErrors?.confirm).toBe("The two passwords don't match.");
    expect(auth.updateUser).not.toHaveBeenCalled();
  });

  it("needs a signed-in session", async () => {
    auth.getUser.mockResolvedValue({ data: { user: null }, error: null });
    await expect(updatePassword(undefined, form(NEW))).rejects.toThrow(
      "REDIRECT:/login?next=%2Faccount%2Freset-password",
    );
    expect(auth.updateUser).not.toHaveBeenCalled();
  });

  it("shows a friendly error when Supabase refuses the new password", async () => {
    auth.updateUser.mockResolvedValue({
      data: null,
      error: { message: "New password should be different from the old password." },
    });
    const state = await updatePassword(undefined, form({ ...NEW, current: "old secret" }));
    expect(state?.error).toBe("Choose a password you haven't used for this account.");
    expect(auth.signOut).not.toHaveBeenCalled();
  });
});

describe("routes", () => {
  it("protects the set-password page and builds the redirect URL", () => {
    expect(isProtectedPath(RESET_PASSWORD_PATH)).toBe(true);
    expect(isProtectedPath("/forgot-password")).toBe(false);
    expect(resetRedirectUrl("https://app.example.com/")).toBe(
      "https://app.example.com/auth/confirm?next=/account/reset-password",
    );
  });
});
