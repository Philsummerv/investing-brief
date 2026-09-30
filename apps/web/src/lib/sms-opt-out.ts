import "server-only";
import { smsEnabled } from "@/lib/flags";
import { createAdminClient } from "@/lib/supabase/admin";

type AdminClient = ReturnType<typeof createAdminClient>;

/**
 * SMS-001 (CONTRACTS C14 "A prior opt-out follows the number"): true when the latest SMS consent event for
 * this E.164 number, from any account or none, is a STOP. Calls `sms_number_opted_out(phone)`, which is
 * service-role only, so this runs on the server with the admin client.
 *
 * - No call while SMS is disabled (`NEXT_PUBLIC_SMS_ENABLED=false`) or without a number: returns false.
 * - A failed lookup returns true (fail closed): asking for SMS consent again is harmless, texting a number
 *   that opted out is not.
 *
 * `getAdmin` is injectable for tests.
 */
export async function isSmsNumberOptedOut(
  phone: string | null | undefined,
  getAdmin: () => AdminClient = createAdminClient,
): Promise<boolean> {
  if (!phone || !smsEnabled()) return false;
  try {
    const { data, error } = await getAdmin().rpc("sms_number_opted_out", { p_phone: phone });
    if (error) throw error;
    return data === true;
  } catch (err) {
    console.error("sms_number_opted_out lookup failed", err);
    return true;
  }
}
