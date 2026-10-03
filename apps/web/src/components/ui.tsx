import Link from "next/link";
import type { ComponentProps, ReactNode } from "react";
import { priceMove } from "@/lib/price";

// Small set of styled primitives. Server-safe (no hooks), usable from client and server components.
// Colors are the design tokens from globals.css (docs/front-end-spec.md §14).

export function cn(...classes: (string | false | null | undefined)[]): string {
  return classes.filter(Boolean).join(" ");
}

type Variant = "primary" | "secondary" | "ghost" | "danger";

// min-h-11 = 44px touch target (spec §14.6).
const buttonBase =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-[10px] px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-not-allowed disabled:opacity-50";

const buttonVariants: Record<Variant, string> = {
  primary: "bg-accent font-semibold text-accent-fg hover:bg-accent-strong",
  secondary: "border border-line-3 bg-transparent text-fg hover:bg-hover",
  ghost: "text-fg-2 hover:bg-hover hover:text-fg",
  danger: "border border-danger-line bg-transparent text-danger hover:bg-danger-bg",
};

export function buttonClass(variant: Variant = "primary", className?: string) {
  return cn(buttonBase, buttonVariants[variant], className);
}

export function Button({
  variant = "primary",
  className,
  type = "button",
  ...props
}: ComponentProps<"button"> & { variant?: Variant }) {
  return <button type={type} className={buttonClass(variant, className)} {...props} />;
}

export function ButtonLink({
  variant = "primary",
  className,
  ...props
}: ComponentProps<typeof Link> & { variant?: Variant }) {
  return <Link className={buttonClass(variant, className)} {...props} />;
}

/** Inline text link in the accent color. */
export const linkClass = "font-medium text-link underline underline-offset-2 hover:text-link-hover";

const fieldBase =
  "block min-h-11 w-full rounded-[10px] border border-line-3 bg-sunken px-3 py-2 text-[15px] text-fg placeholder:text-fg-4 focus:border-accent focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:bg-hover disabled:text-fg-3";

export function Input({ className, ...props }: ComponentProps<"input">) {
  return <input className={cn(fieldBase, className)} {...props} />;
}

export function Select({ className, ...props }: ComponentProps<"select">) {
  return <select className={cn(fieldBase, "pr-8", className)} {...props} />;
}

export function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return <textarea className={cn(fieldBase, className)} {...props} />;
}

export function Label({ className, ...props }: ComponentProps<"label">) {
  return <label className={cn("mb-1.5 block text-sm font-medium text-fg", className)} {...props} />;
}

export function Field({
  label,
  htmlFor,
  hint,
  error,
  children,
}: {
  label: string;
  htmlFor?: string;
  hint?: ReactNode;
  error?: string | null;
  children: ReactNode;
}) {
  return (
    <div>
      <Label htmlFor={htmlFor}>{label}</Label>
      {children}
      {hint && !error ? <p className="mt-1 text-xs text-fg-3">{hint}</p> : null}
      {error ? <p className="mt-1 text-xs text-danger">{error}</p> : null}
    </div>
  );
}

export function Card({ className, ...props }: ComponentProps<"section">) {
  return <section className={cn("rounded-[18px] border border-line bg-card p-6", className)} {...props} />;
}

export function Alert({
  tone = "info",
  className,
  ...props
}: ComponentProps<"div"> & { tone?: "info" | "error" | "success" | "warning" }) {
  const tones = {
    info: "border-line bg-raised text-fg-2",
    error: "border-danger-line bg-danger-bg text-danger",
    // Not green: green is reserved for price moves (spec §14.1).
    success: "border-accent-line bg-accent-soft text-fg",
    warning: "border-warn-line bg-warn-bg text-warn",
  };
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={cn("rounded-xl border px-4 py-3 text-sm", tones[tone], className)}
      {...props}
    />
  );
}

export function Badge({ className, ...props }: ComponentProps<"span">) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border border-line-2 px-2.5 py-0.5 text-xs font-medium text-fg-3",
        className,
      )}
      {...props}
    />
  );
}

export function PageHeader({ title, description, actions }: { title: string; description?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <h1 className="text-[28px] font-bold leading-tight tracking-[-0.02em] text-fg sm:text-[34px]">{title}</h1>
        {description ? <p className="mt-1.5 text-[15px] text-fg-3">{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap gap-2">{actions}</div> : null}
    </div>
  );
}

/** Checkbox + label row used for multi-selects and consent boxes. */
export function CheckboxRow({
  label,
  description,
  className,
  ...props
}: Omit<ComponentProps<"input">, "type"> & { label: ReactNode; description?: ReactNode }) {
  return (
    <label className={cn("flex cursor-pointer items-start gap-3 text-sm text-fg-2", className)}>
      <input
        type="checkbox"
        className="mt-0.5 h-[18px] w-[18px] shrink-0 rounded border-line-3 accent-accent"
        {...props}
      />
      <span>
        {label}
        {description ? <span className="mt-0.5 block text-xs text-fg-3">{description}</span> : null}
      </span>
    </label>
  );
}

/**
 * FR43 importance pill: "Importance n/5" in one neutral grey style for every value. Never colour-coded,
 * never an arrow or icon (compliance). Null reads "Unable to determine accurate importance rating".
 */
export function ImportancePill({ label, className }: { label: string; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border border-pill-line bg-pill-bg px-2.5 py-0.5 font-mono text-xs text-pill-fg",
        className,
      )}
    >
      {label}
    </span>
  );
}

/**
 * A price move: the only place green/red appears, always with ▲/▼ and a +/− sign so colour is never the
 * only signal (a move that rounds to 0.00% is grey with no arrow). Unused until the brief contract carries
 * quotes; kept here so the rule lives in one place.
 */
export function PriceChange({ percent, className }: { percent: number; className?: string }) {
  const move = priceMove(percent);
  const tone = { up: "text-up", down: "text-down", flat: "text-fg-3" }[move.direction];
  return (
    <span className={cn("font-mono tabular-nums", tone, className)}>
      <span aria-hidden>{move.text}</span>
      <span className="sr-only">{move.spoken}</span>
    </span>
  );
}

/** Placeholder brand mark: a rounded square with a small line chart, in the accent colour. */
export function LogoMark({ size = 26, className }: { size?: number; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 26 26" fill="none" aria-hidden className={cn("shrink-0 text-accent", className)}>
      <rect x="1" y="1" width="24" height="24" rx="7" stroke="currentColor" strokeWidth="2" />
      <path d="M7 16l4-4 3 3 5-6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
