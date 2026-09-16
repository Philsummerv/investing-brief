"use server";

import { z } from "zod";
import type { HoldingRow, WatchlistRow } from "@/lib/database.types";
import { personalizationMode } from "@/lib/flags";
import { ACCOUNT_TYPES } from "@/lib/questionnaire";
import { createClient } from "@/lib/supabase/server";

export type ActionResult<T = null> = { ok: true; data: T } | { ok: false; error: string };

const symbolSchema = z
  .string()
  .trim()
  .toUpperCase()
  .regex(/^[A-Z0-9][A-Z0-9.\-/]{0,11}$/, "Invalid symbol");

const holdingSchema = z
  .object({
    symbol: symbolSchema,
    shares: z.number().positive("Shares must be greater than 0").max(1e12).nullable(),
    weight_pct: z.number().min(0).max(100, "Weight must be between 0 and 100").nullable(),
    account_type: z.enum(ACCOUNT_TYPES),
  })
  .refine((h) => h.shares == null || h.weight_pct == null, "Enter shares or a weight, not both");

const importSchema = z.object({
  account_type: z.enum(ACCOUNT_TYPES),
  rows: z
    .array(z.object({ symbol: symbolSchema, shares: z.number().positive().max(1e12).nullable() }))
    .min(1, "Nothing to import")
    .max(500, "Import at most 500 positions at a time"),
});

async function authed() {
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();
  return { supabase, user };
}

function dbError(error: { code?: string; message: string }): string {
  if (error.code === "23503") return "That symbol isn't in our securities list.";
  console.error("holdings action failed", error);
  return "Something went wrong saving your changes. Please try again.";
}

export async function upsertHolding(input: z.input<typeof holdingSchema>): Promise<ActionResult<HoldingRow>> {
  const parsed = holdingSchema.safeParse(input);
  if (!parsed.success) return { ok: false, error: parsed.error.issues[0].message };
  const { supabase, user } = await authed();
  if (!user) return { ok: false, error: "Your session expired. Please log in again." };

  // format_only doesn't use position size, so it isn't stored (data minimization).
  const keepSize = personalizationMode() === "goal_aware";
  const row = {
    ...parsed.data,
    shares: keepSize ? parsed.data.shares : null,
    weight_pct: keepSize ? parsed.data.weight_pct : null,
    user_id: user.id,
  };
  const { data, error } = await supabase
    .from("holdings")
    .upsert(row, { onConflict: "user_id,symbol,account_type" })
    .select()
    .single();
  if (error) return { ok: false, error: dbError(error) };
  return { ok: true, data };
}

export async function deleteHolding(id: string): Promise<ActionResult> {
  if (!z.uuid().safeParse(id).success) return { ok: false, error: "Invalid holding" };
  const { supabase, user } = await authed();
  if (!user) return { ok: false, error: "Your session expired. Please log in again." };

  const { error } = await supabase.from("holdings").delete().eq("id", id).eq("user_id", user.id);
  if (error) return { ok: false, error: dbError(error) };
  return { ok: true, data: null };
}

export async function importHoldings(input: z.input<typeof importSchema>): Promise<ActionResult<HoldingRow[]>> {
  const parsed = importSchema.safeParse(input);
  if (!parsed.success) return { ok: false, error: parsed.error.issues[0].message };
  const { supabase, user } = await authed();
  if (!user) return { ok: false, error: "Your session expired. Please log in again." };

  const rows = parsed.data.rows.map((r) => ({
    user_id: user.id,
    symbol: r.symbol,
    shares: personalizationMode() === "goal_aware" ? r.shares : null,
    weight_pct: null,
    account_type: parsed.data.account_type,
  }));
  const { data, error } = await supabase
    .from("holdings")
    .upsert(rows, { onConflict: "user_id,symbol,account_type" })
    .select();
  if (error) return { ok: false, error: dbError(error) };
  return { ok: true, data };
}

export async function addToWatchlist(symbol: string): Promise<ActionResult<WatchlistRow>> {
  const parsed = symbolSchema.safeParse(symbol);
  if (!parsed.success) return { ok: false, error: parsed.error.issues[0].message };
  const { supabase, user } = await authed();
  if (!user) return { ok: false, error: "Your session expired. Please log in again." };

  const { data, error } = await supabase
    .from("watchlist")
    .upsert({ user_id: user.id, symbol: parsed.data }, { onConflict: "user_id,symbol" })
    .select()
    .single();
  if (error) return { ok: false, error: dbError(error) };
  return { ok: true, data };
}

export async function removeFromWatchlist(symbol: string): Promise<ActionResult> {
  const parsed = symbolSchema.safeParse(symbol);
  if (!parsed.success) return { ok: false, error: parsed.error.issues[0].message };
  const { supabase, user } = await authed();
  if (!user) return { ok: false, error: "Your session expired. Please log in again." };

  const { error } = await supabase.from("watchlist").delete().eq("user_id", user.id).eq("symbol", parsed.data);
  if (error) return { ok: false, error: dbError(error) };
  return { ok: true, data: null };
}
