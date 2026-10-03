export type PriceMove = { direction: "up" | "down" | "flat"; text: string; spoken: string };

/**
 * Display text for a percent price move (spec §14.3): "▲ +1.20%", "▼ −0.84%", or "0.00%" when the move
 * rounds to zero (no arrow, no sign, neutral colour). Uses U+2212 for the minus sign.
 */
export function priceMove(percent: number): PriceMove {
  const abs = Math.abs(percent).toFixed(2);
  if (abs === "0.00" || Number.isNaN(percent)) return { direction: "flat", text: "0.00%", spoken: "unchanged" };
  return percent > 0
    ? { direction: "up", text: `▲ +${abs}%`, spoken: `up ${abs} percent` }
    : { direction: "down", text: `▼ −${abs}%`, spoken: `down ${abs} percent` };
}
