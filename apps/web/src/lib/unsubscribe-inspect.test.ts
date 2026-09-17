import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { createAdminClient } from "@/lib/supabase/admin";
import { inspectUnsubscribeToken } from "@/lib/unsubscribe-inspect";
import { signToken } from "@/lib/unsubscribe-token";
import { fakeAdmin, type FakeAdminOptions } from "@/test/fake-admin";

// UNSUB-001: the GET confirmation page's lookup is read-only. The fake admin client throws on any write.

const SECRET = "test-secret";
const USER_ID = "3f1c2b9a-6d4e-4f8a-9b7c-1a2b3c4d5e6f";
const TOKEN = signToken(USER_ID, SECRET);

function readOnlyAdmin(options: Omit<FakeAdminOptions, "readOnly">) {
  const fake = fakeAdmin({ ...options, readOnly: true });
  const getAdmin = vi.fn(() => fake.client as unknown as ReturnType<typeof createAdminClient>);
  return { fake, getAdmin };
}

beforeEach(() => {
  vi.stubEnv("UNSUBSCRIBE_SIGNING_SECRET", SECRET);
});

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("inspectUnsubscribeToken", () => {
  it("shows the confirm state with a masked email for a subscribed user", async () => {
    const { fake, getAdmin } = readOnlyAdmin({ profile: { email: "jane.doe@example.com", email_unsubscribed: false } });
    await expect(inspectUnsubscribeToken(TOKEN, getAdmin)).resolves.toEqual({
      kind: "confirm",
      masked: "j•••@example.com",
    });
    expect(fake.selects).toEqual([
      { table: "profiles", columns: "email,email_unsubscribed", filter: ["user_id", USER_ID] },
    ]);
    expect(fake.inserts).toEqual([]);
    expect(fake.updates).toEqual([]);
  });

  it("reports an already-unsubscribed user", async () => {
    const { getAdmin } = readOnlyAdmin({ profile: { email: "a@example.com", email_unsubscribed: true } });
    await expect(inspectUnsubscribeToken(TOKEN, getAdmin)).resolves.toEqual({ kind: "already" });
  });

  it("treats a valid token for a missing profile as invalid", async () => {
    const { getAdmin } = readOnlyAdmin({ profile: null });
    await expect(inspectUnsubscribeToken(TOKEN, getAdmin)).resolves.toEqual({ kind: "invalid" });
  });

  it.each([
    ["an empty token", ""],
    ["a bad signature", signToken(USER_ID, "wrong-secret")],
    ["malformed base64", `%%%%.${TOKEN.split(".")[1]}`],
    ["base64 that isn't a user id", `${Buffer.from("hello").toString("base64url")}.${TOKEN.split(".")[1]}`],
    ["an uppercase-tampered payload", `${TOKEN.split(".")[0].toUpperCase()}.${TOKEN.split(".")[1]}`],
  ])("returns invalid for %s without a database lookup", async (_label, token) => {
    const { getAdmin } = readOnlyAdmin({ profile: { email: "a@example.com", email_unsubscribed: false } });
    await expect(inspectUnsubscribeToken(token, getAdmin)).resolves.toEqual({ kind: "invalid" });
    expect(getAdmin).not.toHaveBeenCalled();
  });

  it("falls back to a generic confirm (no email) when the lookup fails", async () => {
    const { getAdmin } = readOnlyAdmin({ profile: null, selectError: { message: "boom" } });
    await expect(inspectUnsubscribeToken(TOKEN, getAdmin)).resolves.toEqual({ kind: "confirm", masked: null });
  });

  it("falls back to a generic confirm when the admin client can't be created", async () => {
    const getAdmin = vi.fn((): ReturnType<typeof createAdminClient> => {
      throw new Error("Missing SUPABASE_SERVICE_ROLE_KEY");
    });
    await expect(inspectUnsubscribeToken(TOKEN, getAdmin)).resolves.toEqual({ kind: "confirm", masked: null });
  });

  it("shows a generic confirm when the signing secret isn't configured (the POST reports the error)", async () => {
    vi.stubEnv("UNSUBSCRIBE_SIGNING_SECRET", "");
    const { getAdmin } = readOnlyAdmin({ profile: null });
    await expect(inspectUnsubscribeToken(TOKEN, getAdmin)).resolves.toEqual({ kind: "confirm", masked: null });
    expect(getAdmin).not.toHaveBeenCalled();
  });
});
