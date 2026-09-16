// Client-side parsing of broker position exports (Fidelity, Schwab, Robinhood-style, generic).
// Pure functions only, so it can be unit tested and run in the browser.

export type Broker = "fidelity" | "schwab" | "robinhood" | "generic";

export type ParsedPosition = {
  /** Normalized symbol, e.g. "BRK.B". */
  symbol: string;
  /** Symbol exactly as it appeared in the file (first occurrence). */
  rawSymbol: string;
  /** Total shares across rows for this symbol; null if the file had no usable quantity. */
  shares: number | null;
};

export type SkippedRow = { line: number; raw: string; reason: string };

export type ParseResult =
  | {
      ok: true;
      broker: Broker;
      headerLine: number;
      symbolColumn: string;
      quantityColumn: string | null;
      positions: ParsedPosition[];
      skipped: SkippedRow[];
    }
  | { ok: false; error: string };

/** RFC 4180-style CSV parser: quoted fields, escaped quotes, CRLF/LF, leading BOM. */
export function parseCsv(text: string): string[][] {
  const input = text.replace(/^﻿/, "");
  const rows: string[][] = [];
  let row: string[] = [];
  let field = "";
  let inQuotes = false;

  for (let i = 0; i < input.length; i++) {
    const ch = input[i];
    if (inQuotes) {
      if (ch === '"') {
        if (input[i + 1] === '"') {
          field += '"';
          i++;
        } else {
          inQuotes = false;
        }
      } else {
        field += ch;
      }
      continue;
    }
    if (ch === '"') {
      inQuotes = true;
    } else if (ch === ",") {
      row.push(field);
      field = "";
    } else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && input[i + 1] === "\n") i++;
      row.push(field);
      rows.push(row);
      row = [];
      field = "";
    } else {
      field += ch;
    }
  }
  if (field !== "" || row.length > 0) {
    row.push(field);
    rows.push(row);
  }
  return rows;
}

const normalizeHeader = (h: string) => h.toLowerCase().replace(/[^a-z0-9]/g, "");

// Compared after normalizeHeader(). Order matters: earlier aliases win.
const SYMBOL_HEADERS = ["symbol", "ticker", "tickersymbol", "securitysymbol", "symbolcusip", "instrument"];
const QUANTITY_HEADERS = [
  "quantity",
  "qtyquantity", // Schwab: "Qty (Quantity)"
  "qty",
  "shares",
  "sharesowned",
  "sharequantity",
  "units",
];

function findColumn(headers: string[], aliases: string[]): number {
  const normalized = headers.map(normalizeHeader);
  for (const alias of aliases) {
    const idx = normalized.indexOf(alias);
    if (idx !== -1) return idx;
  }
  return -1;
}

function detectBroker(headers: string[], preamble: string[][]): Broker {
  const h = new Set(headers.map(normalizeHeader));
  const firstLine = (preamble[0] ?? []).join(" ").toLowerCase();
  if (h.has("accountnumber") && h.has("accountname") && h.has("symbol")) return "fidelity";
  if (h.has("qtyquantity") || h.has("mktvalmarketvalue") || firstLine.includes("positions for")) {
    return "schwab";
  }
  if (h.has("instrument") || h.has("averagecost")) return "robinhood";
  return "generic";
}

const SYMBOL_RE = /^[A-Z][A-Z0-9]{0,5}(?:\.[A-Z0-9]{1,2})?$/;

/**
 * Normalize a broker symbol. Returns null for cash rows, totals and anything that
 * doesn't look like a US ticker. Class shares are normalized to "BRK.B".
 */
export function normalizeSymbol(raw: string): { symbol: string } | { skip: string } {
  const trimmed = raw.trim();
  if (!trimmed) return { skip: "empty" };
  // Fidelity marks core money-market/cash positions with "**", e.g. "SPAXX**".
  if (/\*\*$/.test(trimmed)) return { skip: "cash or core position" };
  const cleaned = trimmed
    .toUpperCase()
    .replace(/\*+$/, "")
    .replace(/\s+/g, " ")
    .replace(/^([A-Z]+)[ /-]([A-Z])$/, "$1.$2");
  if (!SYMBOL_RE.test(cleaned)) return { skip: "not a ticker symbol" };
  return { symbol: cleaned };
}

/** Parse "1,234.50", "$10", "(3)", "--" into a positive number or null. */
export function parseQuantity(raw: string | undefined): number | null {
  if (raw == null) return null;
  const s = raw.trim().replace(/[$,\s]/g, "");
  if (!s || s === "--" || s.toLowerCase() === "n/a") return null;
  const negative = /^\(.*\)$/.test(s) || s.startsWith("-");
  const n = Number.parseFloat(s.replace(/[()]/g, "").replace(/^-/, ""));
  if (!Number.isFinite(n) || negative || n <= 0) return null;
  return n;
}

/** Symbol spellings to try when matching against `securities` (vendors disagree on class shares). */
export function symbolVariants(symbol: string): string[] {
  const m = symbol.match(/^([A-Z0-9]+)\.([A-Z0-9]{1,2})$/);
  if (!m) return [symbol];
  return [symbol, `${m[1]}-${m[2]}`, `${m[1]}/${m[2]}`];
}

const MAX_HEADER_SCAN = 25;

export function parseBrokerCsv(text: string): ParseResult {
  const rows = parseCsv(text).filter((r) => r.some((c) => c.trim() !== ""));
  if (rows.length === 0) return { ok: false, error: "The file is empty." };

  let headerIdx = -1;
  let symbolCol = -1;
  let quantityCol = -1;
  for (let i = 0; i < Math.min(rows.length, MAX_HEADER_SCAN); i++) {
    const s = findColumn(rows[i], SYMBOL_HEADERS);
    if (s === -1) continue;
    const q = findColumn(rows[i], QUANTITY_HEADERS);
    // Prefer a header row with both columns; fall back to symbol-only.
    if (q !== -1) {
      headerIdx = i;
      symbolCol = s;
      quantityCol = q;
      break;
    }
    if (headerIdx === -1) {
      headerIdx = i;
      symbolCol = s;
    }
  }
  if (headerIdx === -1) {
    return {
      ok: false,
      error: "Couldn't find a Symbol or Ticker column. Export positions as CSV from your broker and try again.",
    };
  }

  const headers = rows[headerIdx];
  const broker = detectBroker(headers, rows.slice(0, headerIdx));
  const bySymbol = new Map<string, ParsedPosition>();
  const skipped: SkippedRow[] = [];

  for (let i = headerIdx + 1; i < rows.length; i++) {
    const row = rows[i];
    const rawSymbol = (row[symbolCol] ?? "").trim();
    if (!rawSymbol) continue;
    const result = normalizeSymbol(rawSymbol);
    if ("skip" in result) {
      // Long free-text rows are broker footers/disclaimers; don't clutter the preview with them.
      if (rawSymbol.length <= 30) skipped.push({ line: i + 1, raw: rawSymbol, reason: result.skip });
      continue;
    }
    const shares = quantityCol === -1 ? null : parseQuantity(row[quantityCol]);
    const existing = bySymbol.get(result.symbol);
    if (existing) {
      if (shares != null) existing.shares = (existing.shares ?? 0) + shares;
    } else {
      bySymbol.set(result.symbol, { symbol: result.symbol, rawSymbol, shares });
    }
  }

  const positions = [...bySymbol.values()].map((p) => ({
    ...p,
    shares: p.shares == null ? null : Math.round(p.shares * 1e6) / 1e6,
  }));
  if (positions.length === 0) {
    return { ok: false, error: "No positions found in the file." };
  }

  return {
    ok: true,
    broker,
    headerLine: headerIdx + 1,
    symbolColumn: headers[symbolCol],
    quantityColumn: quantityCol === -1 ? null : headers[quantityCol],
    positions,
    skipped,
  };
}
