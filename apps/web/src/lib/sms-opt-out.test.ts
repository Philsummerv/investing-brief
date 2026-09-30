import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { createAdminClient } from "@/lib/supabase/admin";
import { isSmsNumberOptedOut } from "@/lib/sms-opt-out";

// SMS-001 (arch §16 row 19): the web asks `sms_number_opted_out(phone)` with the service role, and only
// while SMS is enabled.

type AdminClient = ReturnType<typeof createAdminClient>;

type RpcResult = { data: boolean | null; error: { message: string } | null };

function adminWithRpc(result: RpcResult) {
  const rpc = vi.fn<(fn: string, args: { p_phone: string }) => Promise<RpcResult>>(async () => result);
  const getAdmin = vi.fn(() => ({ rpc }) as unknown as AdminClient);
  return { rpc, getAdmin };
}

const PHONE = "+14155550123";

beforeEach(() => {
  vi.stubEnv("NEXT_PUBLIC_SMS_ENABLED", "true");
  vi.spyOn(console, "error").mockImplementation(() => {});
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
});

describe("isSmsNumberOptedOut", () => {
  it("returns the function's answer for the number", async () => {
    const optedOut = adminWithRpc({ data: true, error: null });
    await expect(isSmsNumberOptedOut(PHONE, optedOut.getAdmin)).resolves.toBe(true);
    expect(optedOut.rpc).toHaveBeenCalledWith("sms_number_opted_out", { p_phone: PHONE });

    const clear = adminWithRpc({ data: false, error: null });
    await expect(isSmsNumberOptedOut(PHONE, clear.getAdmin)).resolves.toBe(false);
  });

  it("makes no call while SMS is disabled", async () => {
    vi.stubEnv("NEXT_PUBLIC_SMS_ENABLED", "false");
    const { getAdmin } = adminWithRpc({ data: true, error: null });
    await expect(isSmsNumberOptedOut(PHONE, getAdmin)).resolves.toBe(false);
    expect(getAdmin).not.toHaveBeenCalled();
  });

  it("makes no call without a number", async () => {
    const { getAdmin } = adminWithRpc({ data: true, error: null });
    await expect(isSmsNumberOptedOut(null, getAdmin)).resolves.toBe(false);
    await expect(isSmsNumberOptedOut("", getAdmin)).resolves.toBe(false);
    expect(getAdmin).not.toHaveBeenCalled();
  });

  it("fails closed (consent required again) when the lookup errors", async () => {
    const { getAdmin } = adminWithRpc({ data: null, error: { message: "boom" } });
    await expect(isSmsNumberOptedOut(PHONE, getAdmin)).resolves.toBe(true);

    const throwing = vi.fn((): AdminClient => {
      throw new Error("Missing SUPABASE_SERVICE_ROLE_KEY");
    });
    await expect(isSmsNumberOptedOut(PHONE, throwing)).resolves.toBe(true);
  });
});
