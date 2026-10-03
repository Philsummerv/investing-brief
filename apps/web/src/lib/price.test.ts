import { describe, expect, it } from "vitest";
import { priceMove } from "@/lib/price";

describe("priceMove", () => {
  it("shows an arrow and a sign for up and down moves", () => {
    expect(priceMove(1.2)).toEqual({ direction: "up", text: "▲ +1.20%", spoken: "up 1.20 percent" });
    expect(priceMove(-0.84)).toEqual({ direction: "down", text: "▼ −0.84%", spoken: "down 0.84 percent" });
  });

  it("renders zero, negative zero, and moves that round to zero as flat", () => {
    for (const p of [0, -0, 0.004, -0.004]) {
      expect(priceMove(p)).toEqual({ direction: "flat", text: "0.00%", spoken: "unchanged" });
    }
  });
});
