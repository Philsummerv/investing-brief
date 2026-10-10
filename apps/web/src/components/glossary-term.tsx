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

/**
 * Story 11.2: one marked finance term in the brief, with its plain-English explanation (docs/front-end-spec.md §14.3,
 * "Term explanation"). Opens on tap, click, Enter or Space, and on mouse hover; Esc, a tap elsewhere or moving focus
 * away closes it. The panel follows the term in the DOM, so Tab reaches its controls next and screen readers read it in
 * place; it is drawn fixed on screen so the card's clipping never cuts it off and the text around it never moves.
 */
export function GlossaryTerm({ text, entry, level }: { text: string; entry: GlossaryEntry; level: GlossaryLevel }) {
  const [open, setOpen] = useState(false);
  const [shown, setShown] = useState<GlossaryLevel>(level);
  const wrapRef = useRef<HTMLSpanElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLSpanElement>(null);
  const pinned = useRef(false);
  const hoverTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const panelId = useId();
  const titleId = useId();

  const close = useCallback((refocus = false) => {
    clearTimeout(hoverTimer.current);
    pinned.current = false;
    setOpen(false);
    if (refocus) buttonRef.current?.focus();
  }, []);

  const reposition = useCallback(() => {
    if (buttonRef.current && panelRef.current) place(buttonRef.current, panelRef.current);
  }, []);

  useLayoutEffect(() => {
    if (open) reposition();
  }, [open, shown, reposition]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") close(Boolean(wrapRef.current?.contains(document.activeElement)) || pinned.current);
    };
    const onPointer = (e: PointerEvent) => {
      if (!wrapRef.current?.contains(e.target as Node)) close();
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPointer);
    window.addEventListener("resize", reposition);
    window.addEventListener("scroll", reposition, { capture: true, passive: true });
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPointer);
      window.removeEventListener("resize", reposition);
      window.removeEventListener("scroll", reposition, { capture: true });
    };
  }, [open, close, reposition]);

  useEffect(() => () => clearTimeout(hoverTimer.current), []);

  const onClick = () => {
    if (open && !pinned.current) {
      pinned.current = true; // opened by hover: a click keeps it open
      return;
    }
    if (open) return close();
    pinned.current = true;
    setShown(level);
    setOpen(true);
  };

  const hover = (entering: boolean) => {
    clearTimeout(hoverTimer.current);
    // Moving from the term to its panel leaves and re-enters: keep it open, at the level the reader chose.
    if (pinned.current || (entering && open)) return;
    hoverTimer.current = setTimeout(
      () => {
        if (entering) setShown(level);
        setOpen(entering);
      },
      entering ? 200 : 150,
    );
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
      </button>
      {open ? (
        <span
          ref={panelRef}
          id={panelId}
          role="group"
          aria-labelledby={titleId}
          className="invisible fixed z-50 block rounded-xl border border-line-3 bg-card p-4 text-left text-[14px] font-normal leading-relaxed text-fg-2 shadow-card"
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
            <Link href={askInChatHref(entry.term)} className={control}>
              Ask in chat
            </Link>
          </span>
        </span>
      ) : null}
    </span>
  );
}
