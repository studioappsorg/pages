/**
 * Choosing a section's layout (its variation): each layout is drawn by the server with the section's
 * own content (or sample content when adding) in the site's brand, and shown here as a picture.
 */

import { useEffect, useRef, useState } from 'preact/hooks';
import { api, type Component, type Values, type Variation } from '../api';
import { navigate } from '../router';
import { describe } from '../ui';

type Drawn = Variation & { html: string };

/** One layout as a small picture: the page drawn at desktop width, scaled to fit. */
export function Thumb({ html, title }: { html: string; title: string }) {
  const box = useRef<HTMLDivElement>(null);
  const frame = useRef<HTMLIFrameElement>(null);
  const [scale, setScale] = useState(0.2);
  const [height, setHeight] = useState(600);
  useEffect(() => {
    if (!box.current) return;
    const observer = new ResizeObserver(([entry]) => setScale((entry?.contentRect.width ?? 240) / 1280));
    observer.observe(box.current);
    return () => observer.disconnect();
  }, []);
  const measure = () => {
    // The section's own height (the page around it may be taller).
    const section = frame.current?.contentDocument?.querySelector('.ps-section');
    if (section) setHeight(Math.min(1100, Math.max(120, Math.ceil(section.getBoundingClientRect().bottom))));
  };
  return (
    <div ref={box} class="layout-thumb" style={{ height: `${Math.round(height * scale)}px` }}>
      <iframe ref={frame} title={title} srcdoc={html} sandbox="allow-same-origin" tabIndex={-1} aria-hidden="true"
              style={{ height: `${height}px`, transform: `scale(${scale})` }} onLoad={measure} />
    </div>
  );
}

export function LayoutGrid({ siteId, pageId, component, values, current, onPick, wide }: {
  siteId: string; pageId: string; component: Component; values: Values | null; current: string | null;
  onPick: (variant: string | null) => void; wide?: boolean;
}) {
  const [drawn, setDrawn] = useState<Drawn[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const key = JSON.stringify(values);
  useEffect(() => {
    const timer = setTimeout(() => {
      api.layouts(siteId, { component: component.id, page: pageId, values }).then((r) => setDrawn(r.variations), (e) => setError(describe(e)));
    }, drawn ? 400 : 0);
    return () => clearTimeout(timer);
  }, [siteId, pageId, component.id, key]);
  if (error) return <p class="muted small">{error}</p>;
  if (!drawn) return <p class="muted small">Drawing the layouts…</p>;
  const chosen = current ?? component.variations[0]?.id;
  return (
    <div class={`layout-grid${wide ? ' layout-grid--wide' : ''}`} role="group" aria-label={`${component.name} layouts`}>
      {drawn.map((v) => (
        <button key={v.id} type="button" class="layout-option" aria-pressed={v.id === chosen}
                onClick={() => onPick(v.default ? null : v.id)}>
          <Thumb html={v.html} title={v.name} />
          <span class="layout-option__name">{v.name}</span>
        </button>
      ))}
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
