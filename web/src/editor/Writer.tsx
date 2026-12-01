/**
 * The writing editor for Markdown fields (a post's article): Milkdown Crepe (MIT), so writers see
 * headings, emphasis, lists, quotes, links, pictures and tables as they'll look, and never type
 * Markdown unless they want to. What's saved is plain Markdown, as before.
 *
 * - Styled with the site's brand (its fonts and colours, light or dark like the app).
 * - Pictures are uploaded to the site's media library; the Markdown keeps their media/… address,
 *   which the renderer points at wherever the page is published.
 * - "Focus" opens it full screen for longer writing.
 */

import { Crepe, CrepeFeature } from '@milkdown/crepe';
import { useEffect, useRef, useState } from 'preact/hooks';
import { api } from '../api';
import { BASE } from '../studio';

function styles(siteId: string): void {
  for (const [key, href] of [['writer', `${BASE}/writer.css`], [`writer-${siteId}`, `${BASE}/api/v1/sites/${encodeURIComponent(siteId)}/writer.css`]]) {
    if (document.querySelector(`link[data-${key}]`)) continue;
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = href!;
    link.setAttribute(`data-${key}`, '');
    document.head.appendChild(link);
  }
}

const ADDRESS = /^[a-z][a-z0-9+.-]*:|^\/|^#/i;

export function Writer({ id, label, value, onValue, siteId, base }: {
  id: string; label: string; value: string; onValue: (markdown: string) => void; siteId: string;
  /** The preview's address for the site's files (media/… pictures show from there). */
  base: string;
}) {
  const host = useRef<HTMLDivElement>(null);
  const onValueRef = useRef(onValue);
  onValueRef.current = onValue;
  const [focus, setFocus] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    styles(siteId);
    if (!host.current) return;
    const upload = async (file: File) => (await api.upload(siteId, file)).path;
    const crepe = new Crepe({
      root: host.current,
      defaultValue: value,
      features: { [CrepeFeature.Latex]: false, [CrepeFeature.AI]: false, [CrepeFeature.TopBar]: true },
      featureConfigs: {
        [CrepeFeature.Placeholder]: { text: 'Start writing, or type / for headings, lists, pictures…', mode: 'doc' },
        [CrepeFeature.ImageBlock]: {
          onUpload: upload,
          blockOnUpload: upload,
          inlineOnUpload: upload,
          proxyDomURL: (url: string) => (url && !ADDRESS.test(url) ? `${base}/${url}` : url),
          blockCaptionPlaceholderText: "Describe the picture (for people who can't see it)",
          blockUploadPlaceholderText: 'or paste a link',
        },
      },
    });
    crepe.on((listen) => {
      listen.markdownUpdated((_ctx, markdown, previous) => { if (markdown !== previous) onValueRef.current(markdown); });
    });
    void crepe.create().then(() => setReady(true));
    return () => { void crepe.destroy(); };
  }, [siteId]);

  useEffect(() => {
    if (!focus) return;
    const close = (e: KeyboardEvent) => { if (e.key === 'Escape') setFocus(false); };
    document.addEventListener('keydown', close);
    return () => document.removeEventListener('keydown', close);
  }, [focus]);

  const theme = document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light';
  return (
    <div class={`field writer${focus ? ' writer--focus' : ''}`}>
      <div class="writer__head">
        <span id={`${id}-label`}>{label}</span>
        <button type="button" class="link-btn small" aria-pressed={focus} onClick={() => setFocus(!focus)}>
          {focus ? 'Done' : 'Focus ⤢'}
        </button>
      </div>
      <div class="ps-writer" data-theme={theme} role="group" aria-labelledby={`${id}-label`} aria-busy={!ready}>
        <div ref={host} />
      </div>
    </div>
  );
}

export default Writer;
