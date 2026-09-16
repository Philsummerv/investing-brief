import { describe, expect, it } from "vitest";
import { normalizeSymbol, parseBrokerCsv, parseCsv, parseQuantity, symbolVariants } from "@/lib/csv";

describe("parseCsv", () => {
  it("handles quotes, escaped quotes, CRLF and a BOM", () => {
    const text = '﻿a,"b, c","say ""hi"""\r\n1,2,3\r\n';
    expect(parseCsv(text)).toEqual([
      ["a", "b, c", 'say "hi"'],
      ["1", "2", "3"],
    ]);
  });

  it("keeps a final line without a trailing newline", () => {
    expect(parseCsv("x,y\n1,2")).toEqual([
      ["x", "y"],
      ["1", "2"],
    ]);
  });

  it("supports newlines inside quoted fields", () => {
    expect(parseCsv('a,"line1\nline2"\n')).toEqual([["a", "line1\nline2"]]);
  });
});

describe("helpers", () => {
  it("parses quantities", () => {
    expect(parseQuantity("1,234.5")).toBe(1234.5);
    expect(parseQuantity(" $10 ")).toBe(10);
    expect(parseQuantity("--")).toBeNull();
    expect(parseQuantity("")).toBeNull();
    expect(parseQuantity("(3)")).toBeNull();
    expect(parseQuantity("-3")).toBeNull();
    expect(parseQuantity(undefined)).toBeNull();
  });

  it("normalizes symbols", () => {
    expect(normalizeSymbol("aapl")).toEqual({ symbol: "AAPL" });
    expect(normalizeSymbol("BRK/B")).toEqual({ symbol: "BRK.B" });
    expect(normalizeSymbol("BRK-B")).toEqual({ symbol: "BRK.B" });
    expect(normalizeSymbol("BRK B")).toEqual({ symbol: "BRK.B" });
    expect(normalizeSymbol("SPAXX**")).toEqual({ skip: "cash or core position" });
    expect(normalizeSymbol("Cash & Cash Investments")).toEqual({ skip: "not a ticker symbol" });
    expect(normalizeSymbol("Account Total")).toEqual({ skip: "not a ticker symbol" });
  });

  it("builds class-share variants", () => {
    expect(symbolVariants("BRK.B")).toEqual(["BRK.B", "BRK-B", "BRK/B"]);
    expect(symbolVariants("VTI")).toEqual(["VTI"]);
  });
});

describe("parseBrokerCsv", () => {
  it("parses a Fidelity positions export and aggregates across accounts", () => {
    const csv = [
      "Account Number,Account Name,Symbol,Description,Quantity,Last Price,Last Price Change,Current Value,Today's Gain/Loss Dollar,Percent Of Account,Cost Basis Total,Type",
      "Z12345678,Individual,SPAXX**,HELD IN MONEY MARKET,,,,$1234.56,,10.00%,,Cash,",
      "Z12345678,Individual,AAPL,APPLE INC,10,$230.00,+$1.00,$2300.00,+$10.00,20.00%,$1500.00,Cash,",
      "Z12345678,Individual,BRK/B,BERKSHIRE HATHAWAY INC CL B,2.5,$450.00,+$1.00,$1125.00,,5.00%,$900.00,Cash,",
      "Y87654321,ROTH IRA,AAPL,APPLE INC,5,$230.00,+$1.00,$1150.00,,50.00%,$800.00,Cash,",
      "Y87654321,ROTH IRA,Pending Activity,,,,,$-12.00,,,,,",
      "",
      '"The data and information in this spreadsheet is provided to you solely for your use and is not for distribution."',
      '"Date downloaded 09/16/2026 10:00 AM ET"',
    ].join("\n");

    const result = parseBrokerCsv(csv);
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.broker).toBe("fidelity");
    expect(result.symbolColumn).toBe("Symbol");
    expect(result.quantityColumn).toBe("Quantity");
    expect(result.positions).toEqual([
      { symbol: "AAPL", rawSymbol: "AAPL", shares: 15 },
      { symbol: "BRK.B", rawSymbol: "BRK/B", shares: 2.5 },
    ]);
    expect(result.skipped.map((s) => s.raw)).toEqual(["SPAXX**", "Pending Activity"]);
  });

  it("parses a Schwab export with a preamble line and totals", () => {
    const csv = [
      '"Positions for account Individual ...123 as of 09:30 AM ET, 2026/09/16",,,,',
      "",
      '"Symbol","Description","Qty (Quantity)","Price","Mkt Val (Market Value)","Security Type"',
      '"MSFT","MICROSOFT CORP","1,200","$420.00","$504,000.00","Equity"',
      '"VTI","VANGUARD TOTAL STOCK MARKET ETF","35.125","$280.00","$9,835.00","ETFs & Closed End Funds"',
      '"Cash & Cash Investments","--","--","--","$1,000.00","Cash and Money Market"',
      '"Account Total","--","--","--","$514,835.00","--"',
    ].join("\r\n");

    const result = parseBrokerCsv(csv);
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.broker).toBe("schwab");
    expect(result.headerLine).toBe(2); // blank lines are dropped before scanning
    expect(result.quantityColumn).toBe("Qty (Quantity)");
    expect(result.positions).toEqual([
      { symbol: "MSFT", rawSymbol: "MSFT", shares: 1200 },
      { symbol: "VTI", rawSymbol: "VTI", shares: 35.125 },
    ]);
    expect(result.skipped).toHaveLength(2);
  });

  it("parses a Robinhood-style export", () => {
    const csv = ["Name,Instrument,Quantity,Average Cost,Equity", "Tesla,TSLA,3,210.10,750.00", "NVIDIA,nvda,0.5,100,60"].join(
      "\n",
    );
    const result = parseBrokerCsv(csv);
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.broker).toBe("robinhood");
    expect(result.positions.map((p) => [p.symbol, p.shares])).toEqual([
      ["TSLA", 3],
      ["NVDA", 0.5],
    ]);
  });

  it("parses a generic Ticker/Shares file", () => {
    const result = parseBrokerCsv("Ticker,Shares\nvoo,4\nqqq,\n");
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.broker).toBe("generic");
    expect(result.positions).toEqual([
      { symbol: "VOO", rawSymbol: "voo", shares: 4 },
      { symbol: "QQQ", rawSymbol: "qqq", shares: null },
    ]);
  });

  it("accepts a symbol-only file", () => {
    const result = parseBrokerCsv("Symbol\nAAPL\nMSFT\n");
    expect(result.ok && result.quantityColumn).toBeNull();
    expect(result.ok && result.positions.length).toBe(2);
  });

  it("fails clearly without a symbol column", () => {
    const result = parseBrokerCsv("Name,Amount\nApple,10\n");
    expect(result).toEqual({ ok: false, error: expect.stringContaining("Symbol") });
  });

  it("fails on empty input", () => {
    expect(parseBrokerCsv("\n\n").ok).toBe(false);
  });
});
