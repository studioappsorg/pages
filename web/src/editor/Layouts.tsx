/**
 * Choosing a section's layout (its variation): each layout is drawn by the server with the section's
 * own content (or sample content when adding) in the site's brand, and shown here as a picture.
 */

import { useEffect, useRef, useState } from 'preact/hooks';
import { api, type Component, type Values, type Variation } from '../api';
import { navigate } from '../router';
import { describe } from '../ui';

type Drawn = Variation & { html: string };

/**
 * One layout as a small picture: the section drawn at desktop width, scaled to fit. With `fixed`, every
 * picture is the same size (a 16:10 box): a tall layout is scaled down further and centred, so a row
 * of layouts lines up whatever their heights (0.32).
 */
export function Thumb({ html, title, fixed }: { html: string; title: string; fixed?: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  const frame = useRef<HTMLIFrameElement>(null);
  const [size, setSize] = useState({ w: 240, h: 150 });
  const [height, setHeight] = useState(600);
  useEffect(() => {
    if (!box.current) return;
    const observer = new ResizeObserver(([entry]) => setSize({ w: entry?.contentRect.width ?? 240, h: entry?.contentRect.height ?? 150 }));
    observer.observe(box.current);
    return () => observer.disconnect();
  }, []);
  const measure = () => {
    // The section's own height (the page around it may be taller).
    const section = frame.current?.contentDocument?.querySelector('.ps-section');
    if (section) setHeight(Math.min(1100, Math.max(120, Math.ceil(section.getBoundingClientRect().bottom))));
  };
  const byWidth = size.w / 1280;
  const scale = fixed ? Math.min(byWidth, size.h / height) : byWidth;
  const left = fixed ? Math.max(0, (size.w - 1280 * scale) / 2) : 0;
  const top = fixed ? Math.max(0, (size.h - height * scale) / 2) : 0;
  return (
    <div ref={box} class={`layout-thumb${fixed ? ' layout-thumb--fixed' : ''}`}
         style={fixed ? undefined : { height: `${Math.round(height * scale)}px` }}>
      <iframe ref={frame} title={title} srcdoc={html} sandbox="allow-same-origin" tabIndex={-1} aria-hidden="true"
              style={{ height: `${height}px`, transform: `translate(${left}px, ${top}px) scale(${scale})` }} onLoad={measure} />
    </div>
  );
}

/**
 * The layouts to choose from. In the section editor (`strip`) they sit in one row that scrolls sideways,
 * with ‹ › to move along, so the section's content stays near the top however many layouts there are.
 * When adding a section (`wide`) they fill a grid. Every picture is the same size, with its name under it.
 */
export function LayoutGrid({ siteId, pageId, component, values, current, onPick, wide }: {
  siteId: string; pageId: string; component: Component; values: Values | null; current: string | null;
  onPick: (variant: string | null) => void; wide?: boolean;
}) {
  const [drawn, setDrawn] = useState<Drawn[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const row = useRef<HTMLDivElement>(null);
  const [ends, setEnds] = useState({ start: true, end: true });
  const key = JSON.stringify(values);
  useEffect(() => {
    const timer = setTimeout(() => {
      api.layouts(siteId, { component: component.id, page: pageId, values }).then((r) => setDrawn(r.variations), (e) => setError(describe(e)));
    }, drawn ? 400 : 0);
    return () => clearTimeout(timer);
  }, [siteId, pageId, component.id, key]);
  const chosen = current ?? component.variations[0]?.id;
  const ready = Boolean(drawn);
  const check = () => {
    const el = row.current;
    if (el) setEnds({ start: el.scrollLeft <= 2, end: el.scrollLeft + el.clientWidth >= el.scrollWidth - 2 });
  };
  useEffect(() => {
    const el = row.current;
    if (wide || !el) return;
    // Bring the chosen layout into view, once, when the section opens.
    const picked = el.querySelector<HTMLElement>('[aria-pressed="true"]');
    if (picked) el.scrollLeft = Math.max(0, picked.offsetLeft - el.offsetLeft - 8);
    check();
    const observer = new ResizeObserver(check);
    observer.observe(el);
    return () => observer.disconnect();
  }, [ready, wide]);
  if (error) return <p class="muted small">{error}</p>;
  if (!drawn) return <p class="muted small">Drawing the layouts…</p>;
  const options = drawn.map((v) => (
    <button key={v.id} type="button" class="layout-option" aria-pressed={v.id === chosen} title={v.name}
            onClick={() => onPick(v.default ? null : v.id)}>
      <Thumb html={v.html} title={v.name} fixed />
      <span class="layout-option__name">{v.name}</span>
    </button>
  ));
  if (wide) return <div class="layout-grid layout-grid--wide" role="group" aria-label={`${component.name} layouts`}>{options}</div>;
  const move = (dir: number) => row.current?.scrollBy({ left: dir * Math.max(160, (row.current.clientWidth ?? 300) * 0.8), behavior: 'smooth' });
  return (
    <div class="layout-strip">
      <button type="button" class="layout-strip__move" aria-label="Earlier layouts" disabled={ends.start} onClick={() => move(-1)}>‹</button>
      <div ref={row} class="layout-strip__row" role="group" aria-label={`${component.name} layouts`} onScroll={check}
           onWheel={(e) => {
             // A mouse wheel moves the row sideways; a trackpad's sideways swipe already does.
             const el = row.current;
             if (!el || Math.abs(e.deltaX) > Math.abs(e.deltaY) || el.scrollWidth <= el.clientWidth) return;
             const atEdge = (e.deltaY < 0 && ends.start) || (e.deltaY > 0 && ends.end);
             if (atEdge) return;
             e.preventDefault();
             el.scrollLeft += e.deltaY;
           }}>
        {options}
      </div>
      <button type="button" class="layout-strip__move" aria-label="More layouts" disabled={ends.end} onClick={() => move(1)}>›</button>
    </div>
  );
}

/** Adding a section with more than one layout: choose which first. */
export function LayoutDialog({ siteId, pageId, component, onPick, onClose }: {
  siteId: string; pageId: string; component: Component; onPick: (variant: string | null) => void; onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { ref.current?.showModal(); }, []);
  return (
    <dialog ref={ref} class="modal modal--wide" onClose={onClose} aria-label={`Choose a layout for ${component.name}`}>
      <div class="modal__head">
        <h2>{component.name}: choose a layout</h2>
        <button type="button" class="icon-btn" aria-label="Close" onClick={() => ref.current?.close()}>✕</button>
      </div>
      <div class="modal__body">
        <p class="muted small">You can switch layouts later. Your content stays.
          {component.source !== 'template' && <> None quite right? <button type="button" class="link-btn"
            onClick={() => { ref.current?.close(); navigate(`/builder?type=${encodeURIComponent(component.id)}`); }}>Build a layout</button>.</>}</p>
        <LayoutGrid siteId={siteId} pageId={pageId} component={component} values={null} current={null} wide
                    onPick={(v) => { onPick(v); ref.current?.close(); }} />
      </div>
    </dialog>
  );
}
