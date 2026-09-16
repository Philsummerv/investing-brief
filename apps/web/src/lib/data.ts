import "server-only";
import type { SupabaseClient } from "@supabase/supabase-js";
import type { Database, HoldingRow, ProfileRow } from "@/lib/database.types";

type Client = SupabaseClient<Database>;

export async function loadProfile(supabase: Client, userId: string): Promise<ProfileRow | null> {
  const { data, error } = await supabase.from("profiles").select("*").eq("user_id", userId).maybeSingle();
  if (error) throw error;
  return data;
}

export async function loadHoldingsData(supabase: Client, userId: string) {
  const [holdingsRes, watchlistRes] = await Promise.all([
    supabase.from("holdings").select("*").eq("user_id", userId).order("symbol"),
    supabase.from("watchlist").select("symbol").eq("user_id", userId).order("symbol"),
  ]);
  if (holdingsRes.error) throw holdingsRes.error;
  if (watchlistRes.error) throw watchlistRes.error;

  const holdings: HoldingRow[] = holdingsRes.data;
  const watchlist = watchlistRes.data.map((w) => w.symbol);
  const symbols = [...new Set([...holdings.map((h) => h.symbol), ...watchlist])];

  const names: Record<string, string> = {};
  if (symbols.length > 0) {
    const { data, error } = await supabase.from("securities").select("symbol,name").in("symbol", symbols);
    if (error) throw error;
    for (const s of data) names[s.symbol] = s.name;
  }
  return { holdings, watchlist, names };
}

/** Whether the user has ever recorded an SMS consent (used to decide if a new one is required). */
export async function hasSmsConsent(supabase: Client, userId: string): Promise<boolean> {
  const { data, error } = await supabase
    .from("consents")
    .select("id")
    .eq("user_id", userId)
    .eq("type", "sms")
    .limit(1);
  if (error) throw error;
  return data.length > 0;
}
