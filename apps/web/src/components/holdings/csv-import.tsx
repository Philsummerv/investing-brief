"use client";

import { useState, useTransition } from "react";
import { importHoldings } from "@/lib/actions/holdings";
import { parseBrokerCsv, symbolVariants, type Broker, type ParsedPosition, type SkippedRow } from "@/lib/csv";
import type { AccountType, HoldingRow } from "@/lib/database.types";
import { personalizationMode } from "@/lib/flags";
import { ACCOUNT_TYPES, LABELS } from "@/lib/questionnaire";
import { createClient } from "@/lib/supabase/client";
import { Alert, Badge, Button, Field, Select } from "@/components/ui";

const BROKER_LABELS: Record<Broker, string> = {
  fidelity: "Fidelity",
  schwab: "Charles Schwab",
  robinhood: "Robinhood-style",
  generic: "Generic",
};

const MAX_FILE_BYTES = 2 * 1024 * 1024;
const MATCH_CHUNK = 100;

type PreviewRow = ParsedPosition & { dbSymbol: string | null; name: string | null; include: boolean };

type Preview = {
  fileName: string;
  broker: Broker;
  symbolColumn: string;
  quantityColumn: string | null;
  rows: PreviewRow[];
  skipped: SkippedRow[];
};

export function CsvImport({ onImported }: { onImported: (rows: HoldingRow[]) => void }) {
  const [supabase] = useState(() => createClient());
  // Share counts are only kept in goal_aware mode (data minimization).
  const goalAware = personalizationMode() === "goal_aware";
  const [preview, setPreview] = useState<Preview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [accountType, setAccountType] = useState<AccountType>("taxable");
  const [matching, setMatching] = useState(false);
  const [importing, startImport] = useTransition();

  async function handleFile(file: File | undefined) {
    setError(null);
    setSuccess(null);
    setPreview(null);
    if (!file) return;
    if (file.size > MAX_FILE_BYTES) {
      setError("That file is too large (2 MB max).");
      return;
    }

    const result = parseBrokerCsv(await file.text());
    if (!result.ok) {
      setError(result.error);
      return;
    }

    setMatching(true);
    const variantToSymbol = new Map<string, string>();
    for (const p of result.positions) for (const v of symbolVariants(p.symbol)) variantToSymbol.set(v, p.symbol);
    const variants = [...variantToSymbol.keys()];

    const found = new Map<string, { dbSymbol: string; name: string }>();
    for (let i = 0; i < variants.length; i += MATCH_CHUNK) {
      const { data, error: dbError } = await supabase
        .from("securities")
        .select("symbol,name")
        .in("symbol", variants.slice(i, i + MATCH_CHUNK));
      if (dbError) {
        setMatching(false);
        setError("Couldn't match symbols against our securities list. Please try again.");
        return;
      }
      for (const s of data) {
        const normalized = variantToSymbol.get(s.symbol);
        if (normalized && !found.has(normalized)) found.set(normalized, { dbSymbol: s.symbol, name: s.name });
      }
    }
    setMatching(false);

    setPreview({
      fileName: file.name,
      broker: result.broker,
      symbolColumn: result.symbolColumn,
      quantityColumn: result.quantityColumn,
      skipped: result.skipped,
      rows: result.positions.map((p) => {
        const match = found.get(p.symbol);
        return { ...p, dbSymbol: match?.dbSymbol ?? null, name: match?.name ?? null, include: Boolean(match) };
      }),
    });
  }

  const matched = preview?.rows.filter((r) => r.dbSymbol) ?? [];
  const unmatched = preview?.rows.filter((r) => !r.dbSymbol) ?? [];
  const selected = matched.filter((r) => r.include);

  function toggle(symbol: string) {
    setPreview((p) =>
      p ? { ...p, rows: p.rows.map((r) => (r.symbol === symbol ? { ...r, include: !r.include } : r)) } : p,
    );
  }

  function doImport() {
    setError(null);
    startImport(async () => {
      const result = await importHoldings({
        account_type: accountType,
        rows: selected.map((r) => ({ symbol: r.dbSymbol as string, shares: goalAware ? r.shares : null })),
      });
      if (!result.ok) {
        setError(result.error);
        return;
      }
      onImported(result.data);
      // Keep unmatched symbols visible after import instead of silently dropping them (spec §3.2).
      const notImported = unmatched.map((r) => r.rawSymbol);
      setSuccess(
        `Imported ${result.data.length} holding${result.data.length === 1 ? "" : "s"}.` +
          (notImported.length > 0 ? ` Not imported: ${notImported.join(", ")}. Add them with search.` : ""),
      );
      setPreview(null);
    });
  }

  return (
    <div className="space-y-4">
      <p className="text-sm text-stone-600">
        Export your positions as CSV from Fidelity, Schwab, Robinhood or another broker. The file is read in your
        browser; only the matched symbols{goalAware ? " and share counts" : ""} are saved. We never ask for brokerage
        logins.
      </p>
      <input
        type="file"
        accept=".csv,text/csv"
        aria-label="Broker CSV file"
        onChange={(e) => handleFile(e.target.files?.[0])}
        className="block w-full text-sm text-stone-700 file:mr-3 file:rounded-md file:border file:border-stone-300 file:bg-white file:px-3 file:py-1.5 file:text-sm file:font-medium hover:file:bg-stone-50"
      />
      {matching ? <p className="text-sm text-stone-500">Matching symbols…</p> : null}
      {error ? <Alert tone="error">{error}</Alert> : null}
      {success ? <Alert tone="success">{success}</Alert> : null}

      {preview ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-2 text-sm text-stone-600">
            <span className="font-medium text-stone-800">{preview.fileName}</span>
            <Badge>{BROKER_LABELS[preview.broker]} format</Badge>
            <span>
              Column: “{preview.symbolColumn}”
              {goalAware ? (preview.quantityColumn ? ` and “${preview.quantityColumn}”` : " (no quantity column found)") : ""}
            </span>
          </div>

          <div className="overflow-x-auto rounded-md border border-stone-200">
            <table className="w-full text-left text-sm">
              <thead className="bg-stone-50 text-xs uppercase tracking-wide text-stone-500">
                <tr>
                  <th className="px-3 py-2">Import</th>
                  <th className="px-3 py-2">Symbol</th>
                  <th className="px-3 py-2">Name</th>
                  {goalAware ? <th className="px-3 py-2 text-right">Shares</th> : null}
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {preview.rows.map((r) => (
                  <tr key={r.symbol} className={r.dbSymbol ? "" : "bg-amber-50/60"}>
                    <td className="px-3 py-2">
                      <input
                        type="checkbox"
                        aria-label={`Import ${r.symbol}`}
                        className="h-4 w-4 accent-emerald-800"
                        checked={r.include}
                        disabled={!r.dbSymbol}
                        onChange={() => toggle(r.symbol)}
                      />
                    </td>
                    <td className="px-3 py-2 font-mono font-semibold">{r.dbSymbol ?? r.rawSymbol}</td>
                    <td className="px-3 py-2 text-stone-600">{r.name ?? <span className="text-amber-800">Not found</span>}</td>
                    {goalAware ? <td className="px-3 py-2 text-right tabular-nums">{r.shares ?? "—"}</td> : null}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {unmatched.length > 0 ? (
            <Alert tone="warning">
              <p className="font-medium">
                {unmatched.length} symbol{unmatched.length === 1 ? "" : "s"} not found in our securities list:
              </p>
              <p className="mt-1 font-mono">{unmatched.map((r) => r.rawSymbol).join(", ")}</p>
              <p className="mt-1">Add them with search (the Search tab).</p>
            </Alert>
          ) : null}
          {preview.skipped.length > 0 ? (
            <details className="text-sm text-stone-600">
              <summary className="cursor-pointer">
                {preview.skipped.length} row{preview.skipped.length === 1 ? "" : "s"} skipped (cash, totals, etc.)
              </summary>
              <ul className="mt-2 list-inside list-disc">
                {preview.skipped.map((s) => (
                  <li key={`${s.line}-${s.raw}`}>
                    Line {s.line}: “{s.raw}” — {s.reason}
                  </li>
                ))}
              </ul>
            </details>
          ) : null}

          <div className="flex flex-wrap items-end gap-3">
            <div className="w-56">
              <Field label="Account type for these holdings" htmlFor="import-account-type">
                <Select
                  id="import-account-type"
                  value={accountType}
                  onChange={(e) => setAccountType(e.target.value as AccountType)}
                >
                  {ACCOUNT_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {LABELS.account_types[t]}
                    </option>
                  ))}
                </Select>
              </Field>
            </div>
            <Button onClick={doImport} disabled={importing || selected.length === 0}>
              {importing ? "Importing…" : `Import ${selected.length} holding${selected.length === 1 ? "" : "s"}`}
            </Button>
            <Button variant="ghost" onClick={() => setPreview(null)}>
              Cancel
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
