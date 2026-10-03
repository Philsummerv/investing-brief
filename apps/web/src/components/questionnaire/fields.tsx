"use client";

import type { ReactNode } from "react";
import { cn } from "@/components/ui";

export function Fieldset({ legend, description, children }: { legend: string; description?: ReactNode; children: ReactNode }) {
  return (
    <fieldset className="space-y-3">
      <legend className="text-sm font-semibold text-fg">{legend}</legend>
      {description ? <p className="-mt-1 text-sm text-fg-3">{description}</p> : null}
      {children}
    </fieldset>
  );
}

const optionClass = (checked: boolean) =>
  cn(
    "flex min-h-11 cursor-pointer items-start gap-3 rounded-xl border px-3.5 py-3 text-sm transition-colors",
    checked ? "border-accent bg-accent-soft text-fg" : "border-line-2 bg-sunken text-fg-2 hover:border-line-3",
  );

export function RadioCards<T extends string>({
  name,
  options,
  labels,
  value,
  onChange,
  columns = 1,
  disabledOptions = [],
}: {
  name: string;
  options: readonly T[];
  labels: Record<T, string>;
  value: T | null;
  onChange: (value: T) => void;
  columns?: 1 | 2 | 3;
  disabledOptions?: readonly T[];
}) {
  return (
    <div className={cn("grid gap-2", columns === 2 && "sm:grid-cols-2", columns === 3 && "sm:grid-cols-3")}>
      {options.map((option) => {
        const disabled = disabledOptions.includes(option);
        return (
          <label
            key={option}
            className={cn(optionClass(value === option), disabled && "cursor-not-allowed bg-raised text-fg-4 hover:border-line-2")}
          >
            <input
              type="radio"
              name={name}
              value={option}
              checked={value === option}
              disabled={disabled}
              onChange={() => onChange(option)}
              className="mt-0.5 h-4 w-4 accent-accent"
            />
            <span>{labels[option]}</span>
          </label>
        );
      })}
    </div>
  );
}

export function CheckboxCards<T extends string>({
  name,
  options,
  labels,
  value,
  onChange,
  columns = 2,
}: {
  name: string;
  options: readonly T[];
  labels: Record<T, string>;
  value: readonly T[];
  onChange: (value: T[]) => void;
  columns?: 1 | 2 | 3;
}) {
  const toggle = (option: T) =>
    onChange(value.includes(option) ? value.filter((v) => v !== option) : options.filter((o) => o === option || value.includes(o)));

  return (
    <div className={cn("grid gap-2", columns === 2 && "sm:grid-cols-2", columns === 3 && "sm:grid-cols-3")}>
      {options.map((option) => (
        <label key={option} className={optionClass(value.includes(option))}>
          <input
            type="checkbox"
            name={name}
            value={option}
            checked={value.includes(option)}
            onChange={() => toggle(option)}
            className="mt-0.5 h-4 w-4 accent-accent"
          />
          <span>{labels[option]}</span>
        </label>
      ))}
    </div>
  );
}
