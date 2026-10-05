import { beforeEach, describe, expect, it, vi } from "vitest";
import { requestPasswordReset, updatePassword } from "@/app/(auth)/actions";
import { PASSWORD_UPDATED_PATH, RESET_PASSWORD_PATH, RESET_SENT, resetRedirectUrl } from "@/lib/auth-copy";
import { isProtectedPath } from "@/lib/supabase/proxy";
import { createClient } from "@/lib/supabase/server";

// Story 2.1 AC2: "Forgot password?" and "Set a new password". Supabase and next/navigation are mocked.

vi.mock("@/lib/supabase/server", () => ({ createClient: vi.fn() }));
vi.mock("next/navigation", () => ({
  redirect: vi.fn((url: string) => {
    throw new Error(`REDIRECT:${url}`);
  }),
}));

const auth = {
  resetPasswordForEmail: vi.fn(),
  getUser: vi.fn(),
  updateUser: vi.fn(),
};

function form(fields: Record<string, string>) {
  const fd = new FormData();
  for (const [k, v] of Object.entries(fields)) fd.set(k, v);
  return fd;
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.stubEnv("APP_BASE_URL", "https://app.example.com/");
  vi.spyOn(console, "error").mockImplementation(() => {});
  vi.mocked(createClient).mockResolvedValue({ auth } as unknown as Awaited<ReturnType<typeof createClient>>);
  auth.resetPasswordForEmail.mockResolvedValue({ data: {}, error: null });
  auth.getUser.mockResolvedValue({ data: { user: { id: "u1", email: "pat@example.com" } }, error: null });
  auth.updateUser.mockResolvedValue({ data: {}, error: null });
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

describe("set a new password", () => {
  it("updates the password and returns to the dashboard with a success message", async () => {
    await expect(updatePassword(undefined, form({ password: "correct horse", confirm: "correct horse" }))).rejects.toThrow(
      `REDIRECT:${PASSWORD_UPDATED_PATH}`,
    );
    expect(auth.updateUser).toHaveBeenCalledWith({ password: "correct horse" });
  });

  it("enforces the signup length rule and a matching confirmation", async () => {
    const short = await updatePassword(undefined, form({ password: "short", confirm: "short" }));
    expect(short?.fieldErrors?.password).toBe("Password must be at least 8 characters");
    const mismatch = await updatePassword(undefined, form({ password: "long enough 1", confirm: "long enough 2" }));
    expect(mismatch?.fieldErrors?.confirm).toBe("The two passwords don't match.");
    expect(auth.updateUser).not.toHaveBeenCalled();
  });

  it("needs a signed-in session (the recovery link or a normal login)", async () => {
    auth.getUser.mockResolvedValue({ data: { user: null }, error: null });
    await expect(updatePassword(undefined, form({ password: "correct horse", confirm: "correct horse" }))).rejects.toThrow(
      "REDIRECT:/login?next=%2Faccount%2Freset-password",
    );
    expect(auth.updateUser).not.toHaveBeenCalled();
  });

  it("shows a friendly error when Supabase refuses the new password", async () => {
    auth.updateUser.mockResolvedValue({
      data: null,
      error: { message: "New password should be different from the old password." },
    });
    const state = await updatePassword(undefined, form({ password: "correct horse", confirm: "correct horse" }));
    expect(state?.error).toBe("Choose a password you haven't used for this account.");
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
