/**
 * Simple at first glance, more when you go looking (0.29): a screen's parts as one line each,
 * saying how it's set now, with a button that opens just that part in a pop-up. Nothing on the
 * screen needs scrolling, and the details are one click away.
 */

import type { ComponentChildren } from 'preact';
import { Modal, Pager } from '@studioapps/ui';
import { useEffect, useLayoutEffect, useRef, useState } from 'preact/hooks';

/** Fired when something may have changed what What to do next shows (sides.tsx listens). */
export const CHANGED = 'ps-changed';

export interface Part {
  key: string;
  title: string;
  /** How it's set now, in a few words. */
  summary: ComponentChildren;
  /** A second line: a warning, say. */
  extra?: ComponentChildren;
  /** The button's word: "Change" unless said. */
  action?: string;
  /** Shown under the pop-up's title. */
  intro?: ComponentChildren;
  /** What's in the pop-up. */
  render: () => ComponentChildren;
}

export function PartList({ parts, onClosed }: { parts: Part[]; onClosed?: (key: string) => void }) {
  const [open, setOpen] = useState<string | null>(null);
  const part = parts.find((p) => p.key === open);
  const close = () => {
    if (open) onClosed?.(open);
    setOpen(null);
    window.dispatchEvent(new Event(CHANGED)); // What to do next looks again
  };
  return (
    <>
      <ul class="brand-parts part-list">
        {parts.map((p) => (
          <li key={p.key} class="brand-part">
            <div class="brand-part__text">
              <strong>{p.title}</strong>
              <span class="brand-part__summary">{p.summary}</span>
              {p.extra && <span class="brand-part__extra">{p.extra}</span>}
            </div>
            <button type="button" class="btn btn--small" onClick={() => setOpen(p.key)}>{p.action ?? 'Change'}</button>
          </li>
        ))}
      </ul>
      {part && (
        <Modal title={part.title} intro={part.intro} onClose={close}>
          <div class={`ui-modal__body part-modal part-modal--${part.key}`}>{part.render()}</div>
          <div class="ui-modal__foot">
            <button type="button" class="btn" onClick={close}>Close</button>
          </div>
        </Modal>
      )}
    </>
  );
}

/**
 * A grid of cards (templates, layouts), or a plain list (posts in a side panel), as many as fit
 * the window at a time, with the kit's page buttons for the rest, so nothing needs scrolling. Columns come from the grid's own CSS; rows
 * from the height of a card and the room left below the grid. On phones, everything shows.
 */
export function GridPages<T>({ items, class: cls, label, reset, children }: {
  items: T[]; class: string; reset?: unknown; children: (shown: T[]) => ComponentChildren;
  /** Makes the grid a listbox with this name (pick one of these). */
  label?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [per, setPer] = useState(0);
  const [page, setPage] = useState(0);
  useEffect(() => setPage(0), [reset]);
  useLayoutEffect(() => {
    const at = box.current;
    // In a pop-up (the picture picker), the pop-up's own body is the room; in a side panel (the
    // posts), the panel's; else the tab or screen.
    const pane = at?.closest<HTMLElement>('.ui-modal__body, .modal__body, .side-panel__body')
      ?? at?.closest<HTMLElement>('.ui-tabpage__page, .content');
    if (!at || !pane) return;
    const measure = () => {
      if (!at.offsetParent) return;
      if (innerWidth <= 760) return setPer(items.length);
      const grid = at.querySelector<HTMLElement>(':scope > ul, :scope > div');
      const cards = grid ? Array.from(grid.children) as HTMLElement[] : [];
      if (!grid || !cards.length) return;
      // Cards can differ (a tall layout among short ones): a row is as tall as its tallest.
      const tallest = Math.max(...cards.map((c) => c.offsetHeight));
      const style = getComputedStyle(grid);
      const columns = Math.max(1, style.gridTemplateColumns.split(' ').filter(Boolean).length);
      const gap = parseFloat(style.rowGap) || 0;
      const room = pane.getBoundingClientRect().bottom - grid.getBoundingClientRect().top - 64; // 64: the page buttons
      const rows = Math.max(1, Math.floor((room + gap) / (tallest + gap)));
      setPer((now) => (now === rows * columns ? now : rows * columns));
    };
    // The pane, and the cards themselves: a preview drawing in makes its card taller.
    const watch = new ResizeObserver(measure);
    watch.observe(pane);
    const grid = at.querySelector<HTMLElement>(':scope > ul, :scope > div');
    if (grid) watch.observe(grid);
    measure();
    return () => watch.disconnect();
  }, [items.length]);
  const size = per || items.length || 1;
  const pages = Math.max(1, Math.ceil(items.length / size));
  const at = Math.min(page, pages - 1);
  return (
    <div class="grid-pages" ref={box}>
      <ul class={cls} role={label ? 'listbox' : undefined} aria-label={label}>{children(items.slice(at * size, at * size + size))}</ul>
      <Pager page={at} pages={pages} total={items.length} onPage={setPage} />
    </div>
  );
}
