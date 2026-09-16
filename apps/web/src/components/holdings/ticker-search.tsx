"use client";

import { useEffect, useId, useRef, useState } from "react";
import type { SecurityRow } from "@/lib/database.types";
import { createClient } from "@/lib/supabase/client";
import { cn, Input } from "@/components/ui";

export type SecurityOption = Pick<SecurityRow, "symbol" | "name" | "type" | "exchange">;

const TYPE_LABELS: Record<SecurityRow["type"], string> = {
  stock: "Stock",
  etf: "ETF",
  mutual_fund: "Mutual fund",
  adr: "ADR",
  reit: "REIT",
  other: "Other",
};

export function securityTypeLabel(type: SecurityRow["type"]) {
  return TYPE_LABELS[type] ?? type;
}

function rank(option: SecurityOption, q: string): number {
  const upper = q.toUpperCase();
  if (option.symbol === upper) return 0;
  if (option.symbol.startsWith(upper)) return 1;
  if (option.name.toUpperCase().startsWith(upper)) return 2;
  return 3;
}

/** Ticker autocomplete over `securities` (symbol prefix or name contains). */
export function TickerSearch({
  id,
  placeholder = "Search by ticker or company name",
  onSelect,
  disabled,
}: {
  id?: string;
  placeholder?: string;
  onSelect: (security: SecurityOption) => void;
  disabled?: boolean;
}) {
  const [supabase] = useState(() => createClient());
  const [query, setQuery] = useState("");
  const [options, setOptions] = useState<SecurityOption[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [loading, setLoading] = useState(false);
  const listId = useId();
  const requestSeq = useRef(0);

  useEffect(() => {
    // Keep only characters that are safe inside a PostgREST or() filter.
    const q = query.replace(/[^A-Za-z0-9 .&'-]/g, "").trim();
    if (!q) return;
    const seq = ++requestSeq.current;
    const timer = setTimeout(async () => {
      setLoading(true);
      const { data, error } = await supabase
        .from("securities")
        .select("symbol,name,type,exchange")
        .eq("active", true)
        .or(`symbol.ilike.${q.toUpperCase()}%,name.ilike.%${q}%`)
        .limit(25);
      if (seq !== requestSeq.current) return;
      setLoading(false);
      if (error) {
        setOptions([]);
        return;
      }
      const sorted = [...data].sort((a, b) => rank(a, q) - rank(b, q) || a.symbol.localeCompare(b.symbol));
      setOptions(sorted.slice(0, 8));
      setActive(0);
      setOpen(true);
    }, 200);
    return () => clearTimeout(timer);
  }, [query, supabase]);

  const choose = (option: SecurityOption) => {
    onSelect(option);
    setQuery("");
    setOptions([]);
    setOpen(false);
  };

  const showList = open && query.trim() !== "";

  return (
    <div className="relative">
      <Input
        id={id}
        role="combobox"
        aria-expanded={showList}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={showList && options[active] ? `${listId}-${active}` : undefined}
        autoComplete="off"
        placeholder={placeholder}
        value={query}
        disabled={disabled}
        onChange={(e) => {
          setQuery(e.target.value);
          if (!e.target.value.trim()) {
            setOptions([]);
            setOpen(false);
          }
        }}
        onFocus={() => options.length > 0 && setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onKeyDown={(e) => {
          if (!showList || options.length === 0) return;
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setActive((i) => (i + 1) % options.length);
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((i) => (i - 1 + options.length) % options.length);
          } else if (e.key === "Enter") {
            e.preventDefault();
            choose(options[active]);
          } else if (e.key === "Escape") {
            setOpen(false);
          }
        }}
      />
      {showList ? (
        <ul
          id={listId}
          role="listbox"
          className="absolute z-20 mt-1 max-h-72 w-full overflow-auto rounded-md border border-stone-200 bg-white py-1 shadow-lg"
        >
          {options.length === 0 ? (
            <li className="px-3 py-2 text-sm text-stone-500">{loading ? "Searching…" : "No matches"}</li>
          ) : (
            options.map((option, i) => (
              <li
                key={option.symbol}
                id={`${listId}-${i}`}
                role="option"
                aria-selected={i === active}
                onMouseDown={(e) => {
                  e.preventDefault();
                  choose(option);
                }}
                onMouseEnter={() => setActive(i)}
                className={cn(
                  "flex cursor-pointer items-center justify-between gap-3 px-3 py-2 text-sm",
                  i === active && "bg-stone-100",
                )}
              >
                <span className="min-w-0">
                  <span className="font-mono font-semibold text-stone-900">{option.symbol}</span>{" "}
                  <span className="truncate text-stone-600">{option.name}</span>
                </span>
                <span className="shrink-0 text-xs text-stone-500">
                  {securityTypeLabel(option.type)}
                  {option.exchange ? ` · ${option.exchange}` : ""}
                </span>
              </li>
            ))
          )}
        </ul>
      ) : null}
    </div>
  );
}
