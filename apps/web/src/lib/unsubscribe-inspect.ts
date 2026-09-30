import "server-only";
import { maskEmail } from "@/lib/mask";
import { createAdminClient } from "@/lib/supabase/admin";
import { verifyUnsubscribeToken } from "@/lib/unsubscribe";

export type UnsubscribeLinkState =
  | { kind: "invalid" }
  | { kind: "already" }
  | { kind: "confirm"; masked: string | null };

type AdminClient = ReturnType<typeof createAdminClient>;

/**
 * Read-only look at an email unsubscribe link for the GET confirmation page (spec §3.6).
 * It never writes: corporate mail scanners pre-fetch links, so only POST /api/unsubscribe acts.
 * `getAdmin` is injectable for tests.
 */
export async function inspectUnsubscribeToken(
  token: string,
  getAdmin: () => AdminClient = createAdminClient,
): Promise<UnsubscribeLinkState> {
  if (!token) return { kind: "invalid" };

  let userId: string | null;
  try {
    userId = verifyUnsubscribeToken(token);
  } catch {
    // Misconfigured (no signing secret): show a generic confirm and let the POST report the error.
    return { kind: "confirm", masked: null };
  }
  if (!userId) return { kind: "invalid" };

  try {
    const { data, error } = await getAdmin()
      .from("profiles")
      .select("email,email_unsubscribed")
      .eq("user_id", userId)
      .maybeSingle();
    if (error) throw error;
    if (!data) return { kind: "invalid" };
    if (data.email_unsubscribed) return { kind: "already" };
    return { kind: "confirm", masked: maskEmail(data.email) };
  } catch {
    return { kind: "confirm", masked: null };
  }
}
