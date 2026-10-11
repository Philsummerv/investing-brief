"use client";

import Link from "next/link";
import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import {
  GLOSSARY_LEVEL_LABELS,
  askInChatHref,
  shiftLevel,
  sourceLabel,
  type GlossaryEntry,
  type GlossaryLevel,
} from "@/lib/glossary";
import { cn } from "@/components/ui";

const GAP = 6;
const EDGE = 16;
const PANEL_WIDTH = 320;
const PHONE = 640;

/**
 * Places the panel under the term (above it when there is no room below), or as a sheet along the bottom on phones.
 * Written straight to the element's style: positioning is layout, not React state.
 */
function place(button: HTMLElement, panel: HTMLElement) {
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const px = (n: number | null) => (n === null ? "" : `${Math.round(n)}px`);
  let box: { left: number; right: number | null; top: number | null; bottom: number | null; width: number | null };
  if (vw < PHONE) {
    box = { left: EDGE, right: EDGE, top: null, bottom: EDGE, width: null };
  } else {
    const rect = button.getBoundingClientRect();
    const width = Math.min(PANEL_WIDTH, vw - 2 * EDGE);
    const left = Math.max(EDGE, Math.min(rect.left, vw - width - EDGE));
    const below = rect.bottom + GAP;
    const top = below + panel.offsetHeight > vh - EDGE ? Math.max(EDGE, rect.top - GAP - panel.offsetHeight) : below;
    box = { left, right: null, top, bottom: null, width };
  }
  Object.assign(panel.style, {
    left: px(box.left),
    right: px(box.right),
    top: px(box.top),
    bottom: px(box.bottom),
    width: px(box.width),
    visibility: "visible",
  });
}


/** Fired when a panel opens, so any other open panel closes (QA L4: one at a time). */
const OPEN_EVENT = "glossary-term-open";

type Mode = "closed" | "hover" | "pinned";

/**
 * Story 11.2: one marked finance term in the brief, with its plain-English explanation (docs/front-end-spec.md §14.3,
 * "Term explanation"). Tap, click, Enter or Space opens it ("pinned"); a mouse hover shows a preview that lets the
 * pointer pass through it, so it never blocks the links under it, and closes when the mouse leaves. Esc, Close, a tap
 * elsewhere, moving focus away or opening another term closes it. The panel follows the term in the DOM, so Tab
 * reaches its controls next and screen readers read it in place; it is drawn fixed on screen so the card's clipping
 * never cuts it off and the text around it never moves.
 */
export function GlossaryTerm({ text, entry, level }: { text: string; entry: GlossaryEntry; level: GlossaryLevel }) {
  const [mode, setMode] = useState<Mode>("closed");
  const [shown, setShown] = useState<GlossaryLevel>(level);
  const wrapRef = useRef<HTMLSpanElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLSpanElement>(null);
  const hoverTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const panelId = useId();
  const titleId = useId();
  const open = mode !== "closed";

  const close = useCallback((refocus = false) => {
    clearTimeout(hoverTimer.current);
    setMode("closed");
    if (refocus) buttonRef.current?.focus();
  }, []);

  const show = (next: Exclude<Mode, "closed">) => {
    if (!open) setShown(level);
    setMode(next);
    window.dispatchEvent(new CustomEvent(OPEN_EVENT, { detail: panelId }));
  };

  const reposition = useCallback(() => {
    if (buttonRef.current && panelRef.current) place(buttonRef.current, panelRef.current);
  }, []);

  useLayoutEffect(() => {
    if (open) reposition();
  }, [open, shown, reposition]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") close(mode === "pinned" || Boolean(wrapRef.current?.contains(document.activeElement)));
    };
    const onPointer = (e: PointerEvent) => {
      if (!wrapRef.current?.contains(e.target as Node)) close();
    };
    const onOtherOpen = (e: Event) => {
      if ((e as CustomEvent<string>).detail !== panelId) close();
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPointer);
    window.addEventListener(OPEN_EVENT, onOtherOpen);
    window.addEventListener("resize", reposition);
    window.addEventListener("scroll", reposition, { capture: true, passive: true });
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPointer);
      window.removeEventListener(OPEN_EVENT, onOtherOpen);
      window.removeEventListener("resize", reposition);
      window.removeEventListener("scroll", reposition, { capture: true });
    };
  }, [open, mode, close, reposition, panelId]);

  useEffect(() => () => clearTimeout(hoverTimer.current), []);

  const onClick = () => {
    clearTimeout(hoverTimer.current);
    if (mode === "pinned") return close();
    show("pinned"); // also turns a hover preview into an open panel
  };

  const hover = (entering: boolean) => {
    clearTimeout(hoverTimer.current);
    if (mode === "pinned" || (entering && open)) return;
    hoverTimer.current = setTimeout(() => (entering ? show("hover") : setMode("closed")), entering ? 200 : 150);
  };

  const simpler = shiftLevel(shown, -1);
  const more = shiftLevel(shown, 1);
  const source = entry.sources[0];
  const control =
    "inline-flex min-h-11 items-center rounded-md text-link hover:text-link-hover hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-default disabled:text-fg-4 disabled:no-underline sm:min-h-0";

  return (
    <span
      ref={wrapRef}
      className="inline"
      onPointerEnter={(e) => e.pointerType === "mouse" && hover(true)}
      onPointerLeave={(e) => e.pointerType === "mouse" && hover(false)}
      onBlur={(e) => {
        // Only when focus moves to something else on the page. A click that focuses nothing (Safari doesn't focus
        // buttons on click) leaves relatedTarget null; the outside-tap handler covers those.
        const next = e.relatedTarget as Node | null;
        if (open && next && !wrapRef.current?.contains(next)) close();
      }}
    >
      <button
        ref={buttonRef}
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={onClick}
        className="inline cursor-help rounded-sm p-0 text-left text-inherit underline decoration-line-dot decoration-dotted decoration-1 underline-offset-4 hover:decoration-fg-3 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
      >
        {text}
        <span className="sr-only">, show explanation</span>
      </button>
      {open ? (
        <span
          ref={panelRef}
          id={panelId}
          role="group"
          aria-labelledby={titleId}
          className={cn(
            "invisible fixed z-50 block rounded-xl border border-line-3 bg-card p-4 text-left text-[14px] font-normal leading-relaxed text-fg-2 shadow-card",
            mode === "hover" && "pointer-events-none",
          )}
        >
          <span className="flex items-baseline justify-between gap-3">
            <span id={titleId} className="font-semibold text-fg">
              {entry.term}
            </span>
            <span className="text-[12px] text-fg-4">{GLOSSARY_LEVEL_LABELS[shown]}</span>
          </span>
          <span className="mt-1 block" aria-live="polite">
            {entry.text[shown]}
          </span>
          <span className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-0 text-[13px]">
            <button type="button" className={control} disabled={!simpler} onClick={() => simpler && setShown(simpler)}>
              Simpler
            </button>
            <button type="button" className={control} disabled={!more} onClick={() => more && setShown(more)}>
              More detail
            </button>
            {source ? (
              <a href={source} target="_blank" rel="noopener noreferrer" className={control}>
                {sourceLabel(source)}
                <span aria-hidden>&nbsp;↗</span>
                <span className="sr-only"> (opens the source site)</span>
              </a>
            ) : null}
            <Link href={askInChatHref(entry.ask)} className={control}>
              Ask in chat
            </Link>
            <button type="button" className={cn(control, "ml-auto")} onClick={() => close(true)}>
              Close
              <span className="sr-only"> the {entry.term} explanation</span>
            </button>
          </span>
        </span>
      ) : null}
    </span>
  );
}
