/**
 * The live preview. The editor's current sections (saved or not) are sent to the server, which
 * renders the page with the same renderer as publishing, and the result is shown in a sandboxed
 * frame. The only scripts a page can have are the app's own files (the known libraries and the
 * built-in sections' scripts, see server/studioapps/pages/render/scripts.py), so sliders and tabs
 * work while you edit. Only what changed is changed on screen (see live-frame.tsx), and clicking a
 * section in the preview selects it.
 */

import { useEffect, useRef } from 'preact/hooks';
import { api, type Section } from '../api';
import { LiveFrame, type Live } from '../live-frame';

const EDITOR_CSS = `
[data-ps-section] { cursor: pointer; }
[data-ps-section]:hover { outline: 2px dashed rgb(163 77 38 / .45); outline-offset: -2px; }
[data-ps-section].ps-selected { outline: 2px solid #c4602f; outline-offset: -2px; }
`;

export function Preview({ siteId, pageId, sections, selected, onSelect, width, reloadKey, mode, drawAt }: {
  siteId: string;
  pageId: string;
  sections: Section[];
  selected: string | null;
  onSelect: (id: string) => void;
  width: string;
  reloadKey: number;
  /** The narrowest screen this width stands for (px). */
  drawAt?: number;
  /** The colours to show; auto leaves it to the device. */
  mode: 'auto' | 'light' | 'dark';
}) {
  const live = useRef<Live>(null);
  const missing = useRef(false); // the selected section isn't drawn yet: show it once it is
  const selectedRef = useRef(selected);
  selectedRef.current = selected;
  const onSelectRef = useRef(onSelect);
  onSelectRef.current = onSelect;

  // Re-render shortly after the sections stop changing.
  useEffect(() => {
    let cancelled = false;
    const timer = setTimeout(() => {
      api.previewHtml(siteId, pageId, sections.map(({ id, component, variant, values }) => ({ id, component, variant, values })))
        .then((html) => { if (!cancelled) live.current?.show(html, pageId); })
        .catch(() => undefined);
    }, 180);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [siteId, pageId, sections, reloadKey]);

  const markSelected = (scrollIntoView: boolean) => {
    const doc = live.current?.doc;
    if (!doc) return;
    const id = selectedRef.current;
    const el = id ? doc.querySelector(`[data-ps-section="${CSS.escape(id)}"]`) : null;
    doc.querySelectorAll('.ps-selected').forEach((other) => { if (other !== el) other.classList.remove('ps-selected'); });
    el?.classList.add('ps-selected');
    if (el && (scrollIntoView || missing.current)) el.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    missing.current = !!id && !el;
  };

  useEffect(() => markSelected(true), [selected]);

  const applyMode = () => {
    const root = live.current?.doc?.documentElement;
    if (root && mode !== 'auto') root.dataset.theme = mode;
  };
  useEffect(applyMode, [mode]);

  const onReady = (doc: Document, opened: boolean) => {
    const style = doc.createElement('style');
    style.textContent = EDITOR_CSS;
    doc.head.append(style);
    applyMode();
    if (opened) missing.current = false;
    markSelected(false);
    if (opened) doc.querySelector('.ps-selected')?.scrollIntoView({ block: 'nearest' });
    doc.addEventListener('click', (event) => {
      const target = event.target as Element | null;
      if (target?.closest('a, summary')) event.preventDefault(); // stay on this page while editing
      const id = target?.closest('[data-ps-section]')?.getAttribute('data-ps-section');
      if (id) onSelectRef.current(id);
    }, true);
  };

  return (
    <LiveFrame live={live} width={width} drawAt={drawAt} title="Page preview" sandbox="allow-same-origin allow-scripts"
               onReady={onReady} onChange={() => markSelected(false)} />
  );
}
