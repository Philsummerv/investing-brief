"use client";

import { useState, useTransition } from "react";
import {
  addToWatchlist,
  deleteHolding,
  removeFromWatchlist,
  upsertHolding,
} from "@/lib/actions/holdings";
import type { AccountType, HoldingRow } from "@/lib/database.types";
import { personalizationMode } from "@/lib/flags";
import { ACCOUNT_TYPES, LABELS } from "@/lib/questionnaire";
import { CsvImport } from "@/components/holdings/csv-import";
import { TickerSearch, type SecurityOption } from "@/components/holdings/ticker-search";
import { Alert, Button, Card, Field, Input, Select } from "@/components/ui";

type AmountMode = "none" | "shares" | "weight";

export type HoldingsEditorProps = {
  initialHoldings: HoldingRow[];
  initialWatchlist: string[];
  /** symbol -> name for display */
  names: Record<string, string>;
  onChange?: (counts: { holdings: number; watchlist: number }) => void;
};

function formatAmount(h: HoldingRow): string {
  if (h.shares != null) return `${Number(h.shares).toLocaleString("en-US", { maximumFractionDigits: 6 })} sh`;
  if (h.weight_pct != null) return `${Number(h.weight_pct)}%`;
  return "—";
}

export function HoldingsEditor({ initialHoldings, initialWatchlist, names: initialNames, onChange }: HoldingsEditorProps) {
  const [holdings, setHoldings] = useState(initialHoldings);
  const [watchlist, setWatchlist] = useState(initialWatchlist);
  const [names, setNames] = useState(initialNames);
  const [pending, startTransition] = useTransition();
  const [error, setError] = useState<string | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const goalAware = personalizationMode() === "goal_aware";

  const [selected, setSelected] = useState<SecurityOption | null>(null);
  const [mode, setMode] = useState<AmountMode>("shares");
  const [amount, setAmount] = useState("");
  const [accountType, setAccountType] = useState<AccountType>("taxable");
  const [tab, setTab] = useState<"search" | "csv">("search");

  const update = (nextHoldings: HoldingRow[], nextWatchlist: string[]) => {
    setHoldings(nextHoldings);
    setWatchlist(nextWatchlist);
    onChange?.({ holdings: nextHoldings.length, watchlist: nextWatchlist.length });
  };

  const rememberName = (s: SecurityOption) => setNames((n) => ({ ...n, [s.symbol]: s.name }));

  function mergeHoldings(rows: HoldingRow[]): HoldingRow[] {
    const byId = new Map(holdings.map((h) => [h.id, h]));
    for (const r of rows) byId.set(r.id, r);
    return [...byId.values()].sort((a, b) => a.symbol.localeCompare(b.symbol));
  }

  function addHolding() {
    if (!selected) return;
    setError(null);
    const value = amount.trim() === "" ? null : Number(amount);
    if (value != null && !Number.isFinite(value)) {
      setError("Enter a number.");
      return;
    }
    startTransition(async () => {
      const result = await upsertHolding({
        symbol: selected.symbol,
        shares: goalAware && mode === "shares" ? value : null,
        weight_pct: goalAware && mode === "weight" ? value : null,
        account_type: accountType,
      });
      if (!result.ok) {
        setError(result.error);
        return;
      }
      rememberName(selected);
      const next = mergeHoldings([result.data]);
      update(next, watchlist);
      setAnnouncement(`${selected.symbol} added. ${next.length} holding${next.length === 1 ? "" : "s"}.`);
      setSelected(null);
      setAmount("");
    });
  }

  function removeHolding(id: string) {
    setError(null);
    startTransition(async () => {
      const result = await deleteHolding(id);
      if (!result.ok) return setError(result.error);
      update(
        holdings.filter((h) => h.id !== id),
        watchlist,
      );
    });
  }

  function watch(security: SecurityOption) {
    setError(null);
    if (watchlist.includes(security.symbol)) return;
    startTransition(async () => {
      const result = await addToWatchlist(security.symbol);
      if (!result.ok) return setError(result.error);
      rememberName(security);
      update(holdings, [...watchlist, security.symbol].sort());
    });
  }

  function unwatch(symbol: string) {
    setError(null);
    startTransition(async () => {
      const result = await removeFromWatchlist(symbol);
      if (!result.ok) return setError(result.error);
      update(
        holdings,
        watchlist.filter((s) => s !== symbol),
      );
    });
  }

  const tabClass = (active: boolean) =>
    `inline-flex min-h-11 items-center rounded-lg px-3 text-sm font-medium ${active ? "bg-accent-soft text-fg ring-1 ring-accent-line" : "text-fg-3 hover:bg-hover"}`;

  return (
    <div className="space-y-6">
      <p className="sr-only" role="status" aria-live="polite">
        {announcement}
      </p>
      <Alert tone="info">
        <p>Holdings added now are covered from the next trading day.</p>
        <p className="mt-1">
          We use your holdings only to decide which news to include. Nothing here is a judgment about whether any
          investment suits you.
        </p>
      </Alert>
      {error ? <Alert tone="error">{error}</Alert> : null}

      <Card>
        <div className="mb-4 flex items-center justify-between gap-4">
          <h2 className="text-lg font-semibold">Add holdings</h2>
          <div className="flex gap-1" role="tablist">
            <button type="button" role="tab" aria-selected={tab === "search"} className={tabClass(tab === "search")} onClick={() => setTab("search")}>
              Search
            </button>
            <button type="button" role="tab" aria-selected={tab === "csv"} className={tabClass(tab === "csv")} onClick={() => setTab("csv")}>
              Import CSV
            </button>
          </div>
        </div>

        {tab === "search" ? (
          <div className="space-y-4">
            {selected ? (
              <div className="flex items-center justify-between rounded-xl border border-accent-line bg-accent-soft px-3 py-2 text-sm">
                <span>
                  <span className="font-mono font-semibold">{selected.symbol}</span>{" "}
                  <span className="text-fg-3">{selected.name}</span>
                </span>
                <button type="button" className="text-fg-3 underline" onClick={() => setSelected(null)}>
                  Change
                </button>
              </div>
            ) : (
              <Field label="Ticker" htmlFor="holding-search">
                <TickerSearch id="holding-search" onSelect={setSelected} />
              </Field>
            )}

            <div className="grid gap-4 sm:grid-cols-3">
              {/* Position size is only used for ranking in goal_aware mode; format_only doesn't collect it. */}
              {goalAware ? (
                <>
                  <Field label="Position size (optional)" htmlFor="holding-mode" hint="Used to rank news by how much you hold.">
                    <Select id="holding-mode" value={mode} onChange={(e) => setMode(e.target.value as AmountMode)}>
                      <option value="shares">Number of shares</option>
                      <option value="weight">% of portfolio</option>
                      <option value="none">Skip</option>
                    </Select>
                  </Field>
                  {mode !== "none" ? (
                    <Field label={mode === "shares" ? "Shares" : "Weight %"} htmlFor="holding-amount">
                      <Input
                        id="holding-amount"
                        type="number"
                        inputMode="decimal"
                        min={0}
                        max={mode === "weight" ? 100 : undefined}
                        step="any"
                        value={amount}
                        onChange={(e) => setAmount(e.target.value)}
                      />
                    </Field>
                  ) : (
                    <div />
                  )}
                </>
              ) : null}
              <Field label="Account type" htmlFor="holding-account">
                <Select id="holding-account" value={accountType} onChange={(e) => setAccountType(e.target.value as AccountType)}>
                  {ACCOUNT_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {LABELS.account_types[t]}
                    </option>
                  ))}
                </Select>
              </Field>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button onClick={addHolding} disabled={!selected || pending}>
                Add holding
              </Button>
              <Button
                variant="secondary"
                onClick={() => {
                  if (selected) {
                    watch(selected);
                    setSelected(null);
                  }
                }}
                disabled={!selected || pending}
              >
                Add to watchlist instead
              </Button>
            </div>
          </div>
        ) : (
          <CsvImport
            onImported={(rows) => {
              update(mergeHoldings(rows), watchlist);
            }}
          />
        )}
      </Card>

      <Card>
        <h2 className="mb-4 text-lg font-semibold">
          Your holdings <span className="text-sm font-normal text-fg-3">({holdings.length})</span>
        </h2>
        {holdings.length === 0 ? (
          <p className="text-sm text-fg-3">No holdings yet. Add one above or import a file.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm" aria-label="Holdings">
              <thead className="text-xs uppercase tracking-wide text-fg-3">
                <tr>
                  <th className="py-3 pr-3">Symbol</th>
                  <th className="py-3 pr-3">Name</th>
                  <th className="py-3 pr-3">Account</th>
                  {goalAware ? <th className="py-3 pr-3 text-right">Size</th> : null}
                  <th className="py-2" />
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {holdings.map((h) => (
                  <tr key={h.id}>
                    <td className="py-3 pr-3 font-mono font-semibold">{h.symbol}</td>
                    <td className="py-3 pr-3 text-fg-3">{names[h.symbol] ?? ""}</td>
                    <td className="py-3 pr-3 text-fg-3">{LABELS.account_types[h.account_type]}</td>
                    {goalAware ? <td className="py-3 pr-3 text-right tabular-nums">{formatAmount(h)}</td> : null}
                    <td className="py-1 text-right">
                      <Button variant="ghost" className="px-2 py-1" onClick={() => removeHolding(h.id)} disabled={pending} aria-label={`Remove ${h.symbol}`}>
                        Remove
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card>
        <h2 className="mb-1 text-lg font-semibold">Watchlist</h2>
        <p className="mb-4 text-sm text-fg-3">Tickers you don&apos;t own but want to follow.</p>
        <div className="mb-4 max-w-md">
          <TickerSearch id="watch-search" placeholder="Add a ticker to your watchlist" onSelect={watch} disabled={pending} />
        </div>
        {watchlist.length === 0 ? (
          <p className="text-sm text-fg-3">Nothing on your watchlist.</p>
        ) : (
          <ul className="flex flex-wrap gap-2" aria-label="Watchlist">
            {watchlist.map((symbol) => (
              <li key={symbol} className="inline-flex items-center gap-2 rounded-full border border-line bg-raised py-1 pl-3 pr-1 text-sm">
                <span className="font-mono font-semibold">{symbol}</span>
                <button
                  type="button"
                  onClick={() => unwatch(symbol)}
                  disabled={pending}
                  aria-label={`Remove ${symbol} from watchlist`}
                  className="inline-flex h-8 w-8 items-center justify-center rounded-full text-fg-3 hover:bg-line-2 hover:text-fg"
                >
                  ×
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
