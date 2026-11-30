/**
 * Pages: the site's pages down the left, and the selected page previewed on the right at
 * desktop, tablet or phone width. Editing sections arrives in 0.2; in 0.1 this shows each page
 * exactly as visitors will see it.
 */

import { useEffect, useRef, useState } from 'preact/hooks';
import { api, type PageSummary, type SiteSummary } from '../api';
import { navigate } from '../router';
import { oneOf, usePref } from '../prefs';

type Width = 'desktop' | 'tablet' | 'phone';
const WIDTHS: Record<Width, string> = { desktop: '100%', tablet: '820px', phone: '390px' };
const isWidth = oneOf<Width>('desktop', 'tablet', 'phone');
const isListWidth = (v: unknown): v is number => typeof v === 'number' && v >= 200 && v <= 520;

export function Pages({ siteId, pageId }: { siteId?: string; pageId?: string }) {
  const [sites, setSites] = useState<SiteSummary[] | null>(null);
  const [pages, setPages] = useState<PageSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [width, setWidth] = usePref<Width>('preview-width', 'desktop', isWidth);
  const [listWidth, setListWidth] = usePref<number>('pages-list-width', 280, isListWidth);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    api.sites().then(setSites, (e: Error) => setError(e.message));
  }, []);

  // No site in the address: go to the first one.
  useEffect(() => {
    if (!siteId && sites && sites.length) navigate(`/pages/${sites[0]!.id}`, { replace: true });
  }, [siteId, sites]);

  useEffect(() => {
    if (!siteId) return;
    setPages(null);
    api.pages(siteId).then(setPages, (e: Error) => setError(e.message));
  }, [siteId]);

  // No page chosen: show the home page (or the first).
  useEffect(() => {
    if (siteId && !pageId && pages && pages.length) {
      const home = pages.find((p) => p.slug === '/') ?? pages[0]!;
      navigate(`/pages/${siteId}/${home.id}`, { replace: true });
    }
  }, [siteId, pageId, pages]);

  const current = pages?.find((p) => p.id === pageId);

  if (error) return <main class="content"><div class="notice notice--error">{error}</div></main>;
  if (sites && !sites.length)
    return (
      <main class="content">
        <div class="empty"><h2>No sites yet</h2><p>Creating sites from templates arrives in 0.4.</p></div>
      </main>
    );

  return (
    <div class="workspace" style={{ '--ws-list': `${listWidth}px` }}>
      <aside class="workspace__list" aria-label="Pages">
        {sites && sites.length > 1 && (
          <label class="site-picker">
            <span class="panel-title">Site</span>
            <select value={siteId} onChange={(e) => navigate(`/pages/${(e.target as HTMLSelectElement).value}`)}>
              {sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
        )}
        <h2 class="panel-title">{sites?.find((s) => s.id === siteId)?.name ?? 'Pages'}</h2>
        <ul class="page-list">
          {(pages ?? []).map((p) => (
            <li key={p.id}>
              <button type="button" class={`page-list__item${p.id === pageId ? ' is-active' : ''}`}
                      aria-current={p.id === pageId ? 'page' : undefined}
                      onClick={() => navigate(`/pages/${siteId}/${p.id}`)}>
                <span class="page-list__title">{p.title}</span>
                <span class="page-list__meta">{p.slug} · {p.section_count} sections</span>
              </button>
            </li>
          ))}
        </ul>
      </aside>
      <Resizer value={listWidth} onChange={setListWidth} />
      <section class="workspace__main" aria-label="Preview">
        <div class="preview-bar">
          <div class="preview-bar__title">
            <h1>{current?.title ?? '…'}</h1>
            {current && <span class="muted small">{current.slug}</span>}
          </div>
          <div class="segmented" role="group" aria-label="Preview width">
            {(Object.keys(WIDTHS) as Width[]).map((w) => (
              <button key={w} type="button" aria-pressed={width === w} onClick={() => setWidth(w)}>
                {w[0]!.toUpperCase() + w.slice(1)}
              </button>
            ))}
          </div>
          <div class="actions">
            <button type="button" class="btn" onClick={() => setReloadKey((k) => k + 1)}>Reload</button>
            {siteId && current && (
              <a class="btn" href={api.siteUrl(siteId, current.slug)} target="_blank" rel="noopener">Open site ↗</a>
            )}
          </div>
        </div>
        <div class="preview-stage">
          {siteId && pageId && (
            <iframe key={`${pageId}:${reloadKey}`} class="preview-frame" style={{ width: WIDTHS[width] }}
                    title={`Preview of ${current?.title ?? 'page'}`} src={api.previewUrl(siteId, pageId)} />
          )}
        </div>
      </section>
    </div>
  );
}

/** The drag handle between the page list and the preview. Arrow keys work too. */
function Resizer({ value, onChange }: { value: number; onChange: (v: number) => void }) {
  const start = useRef<{ x: number; w: number } | null>(null);
  const clamp = (v: number) => Math.max(200, Math.min(520, Math.round(v)));
  const onPointerDown = (e: PointerEvent) => {
    start.current = { x: e.clientX, w: value };
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
  };
  const onPointerMove = (e: PointerEvent) => {
    if (start.current) onChange(clamp(start.current.w + e.clientX - start.current.x));
  };
  const onPointerUp = () => {
    start.current = null;
  };
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'ArrowLeft') onChange(clamp(value - 16));
    if (e.key === 'ArrowRight') onChange(clamp(value + 16));
  };
  return (
    <button type="button" class="workspace__resize" aria-label="Resize the page list"
            onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerUp}
            onKeyDown={onKeyDown} />
  );
}
