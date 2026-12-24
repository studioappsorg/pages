/**
 * The live preview. The editor's current sections (saved or not) are sent to the server, which
 * renders the page with the same renderer as publishing, and the result is shown in a sandboxed
 * frame. The only scripts a page can have are the app's own files (the known libraries and the
 * built-in sections' scripts, see server/studioapps/pages/render/scripts.py), so sliders and tabs
 * work while you edit. Scroll position is kept between updates, and clicking a section in the
 * preview selects it.
 */

import { useEffect, useRef } from 'preact/hooks';
import { api, type Section } from '../api';

const EDITOR_CSS = `
[data-ps-section] { cursor: pointer; }
[data-ps-section]:hover { outline: 2px dashed rgb(163 77 38 / .45); outline-offset: -2px; }
[data-ps-section].ps-selected { outline: 2px solid #c4602f; outline-offset: -2px; }
`;

export function Preview({ siteId, pageId, sections, selected, onSelect, width, reloadKey }: {
  siteId: string;
  pageId: string;
  sections: Section[];
  selected: string | null;
  onSelect: (id: string) => void;
  width: string;
  reloadKey: number;
}) {
  const frame = useRef<HTMLIFrameElement>(null);
  const scroll = useRef(0);
  const fresh = useRef(true); // the page has just been opened: show the section being worked on
  const selectedRef = useRef(selected);
  selectedRef.current = selected;
  const onSelectRef = useRef(onSelect);
  onSelectRef.current = onSelect;

  // Re-render shortly after the sections stop changing.
  useEffect(() => {
    let cancelled = false;
    const timer = setTimeout(() => {
      api.previewHtml(siteId, pageId, sections.map(({ id, component, variant, values }) => ({ id, component, variant, values })))
        .then((html) => {
          const el = frame.current;
          if (cancelled || !el) return;
          scroll.current = el.contentWindow?.scrollY ?? scroll.current;
          el.srcdoc = html;
        })
        .catch(() => undefined);
    }, 180);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [siteId, pageId, sections, reloadKey]);

  useEffect(() => {
    scroll.current = 0;
    fresh.current = true;
  }, [pageId]);

  const markSelected = (scrollIntoView: boolean) => {
    const doc = frame.current?.contentDocument;
    if (!doc) return;
    doc.querySelectorAll('.ps-selected').forEach((el) => el.classList.remove('ps-selected'));
    const id = selectedRef.current;
    if (!id) return;
    const el = doc.querySelector(`[data-ps-section="${CSS.escape(id)}"]`);
    el?.classList.add('ps-selected');
    if (scrollIntoView) el?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  };

  useEffect(() => markSelected(true), [selected]);

  const onLoad = () => {
    const el = frame.current;
    const doc = el?.contentDocument;
    if (!el || !doc) return;
    const style = doc.createElement('style');
    style.textContent = EDITOR_CSS;
    doc.head.append(style);
    el.contentWindow?.scrollTo(0, scroll.current);
    markSelected(false);
    if (fresh.current && selectedRef.current) {
      fresh.current = false;
      doc.querySelector('.ps-selected')?.scrollIntoView({ block: 'nearest' });
    }
    doc.addEventListener('click', (event) => {
      const target = event.target as Element | null;
      if (target?.closest('a, summary')) event.preventDefault(); // stay on this page while editing
      const id = target?.closest('[data-ps-section]')?.getAttribute('data-ps-section');
      if (id) onSelectRef.current(id);
    }, true);
  };

  return (
    <iframe ref={frame} class="preview-frame" style={{ width }} title="Page preview"
            sandbox="allow-same-origin allow-scripts" onLoad={onLoad} />
  );
}
