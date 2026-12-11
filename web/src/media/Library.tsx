/**
 * The media library grid with uploading (button or drag and drop). Used by the Media screen and,
 * in picking mode, by image fields.
 */

import { useEffect, useRef, useState } from 'preact/hooks';
import { GridPages } from '../parts';
import { api, type MediaItem } from '../api';
import { describe, Notice } from '../ui';

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function useMedia(siteId: string | null): [MediaItem[] | null, (items: MediaItem[]) => void, string | null] {
  const [items, setItems] = useState<MediaItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!siteId) return;
    api.media(siteId).then(setItems, (e: unknown) => setError(describe(e)));
  }, [siteId]);
  return [items, setItems, error];
}

const ACCEPT: Record<string, string> = {
  image: 'image/jpeg,image/png,image/webp,image/gif,image/avif',
  video: 'video/mp4,video/webm',
  file: 'application/pdf',
};

export function Library({ siteId, items, onItems, selected, onSelect, onPick, kind }: {
  siteId: string;
  /** Show (and accept) only this kind. */
  kind?: 'image' | 'video' | 'file';
  items: MediaItem[];
  onItems: (items: MediaItem[]) => void;
  selected?: string | null;
  onSelect?: (item: MediaItem) => void;
  /** Picking mode: double-click (or Enter) chooses. */
  onPick?: (item: MediaItem) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [over, setOver] = useState(false);

  const upload = async (files: FileList | File[]) => {
    setError(null);
    const list = [...files];
    setBusy((n) => n + list.length);
    let added: MediaItem[] = [];
    for (const file of list) {
      try {
        added = [await api.upload(siteId, file), ...added];
      } catch (e) {
        setError(`${file.name}: ${describe(e)}`);
      } finally {
        setBusy((n) => n - 1);
      }
    }
    if (added.length) {
      onItems([...added, ...items]);
      onSelect?.(added[0]!);
    }
  };

  return (
    <div class={`library${over ? ' is-over' : ''}`}
         onDragOver={(e) => { if (e.dataTransfer?.types.includes('Files')) { e.preventDefault(); setOver(true); } }}
         onDragLeave={(e) => { if (e.currentTarget === e.target) setOver(false); }}
         onDrop={(e) => { e.preventDefault(); setOver(false); if (e.dataTransfer?.files.length) void upload(e.dataTransfer.files); }}>
      <div class="library__bar">
        <button type="button" class="btn btn--primary" onClick={() => input.current?.click()}>
          Upload {kind === 'file' ? 'files' : kind === 'video' ? 'videos' : kind === 'image' ? 'images' : ''}
        </button>
        <span class="muted small">
          {busy ? `Uploading ${busy}…` : kind === 'file' ? 'or drop them here. PDFs up to 100 MB.'
            : kind === 'video' ? 'or drop them here. MP4 or WebM up to 100 MB.'
            : kind === 'image' ? 'or drop them here. JPEG, PNG, WebP, GIF or AVIF, up to 20 MB.'
            : 'or drop them here. Images up to 20 MB; PDFs and MP4 or WebM videos up to 100 MB.'}
        </span>
        <input ref={input} type="file" accept={kind ? ACCEPT[kind] : Object.values(ACCEPT).join(',')} multiple hidden
               onChange={(e) => { if (e.currentTarget.files) void upload(e.currentTarget.files); e.currentTarget.value = ''; }} />
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      {(kind ? items.filter((i) => i.kind === kind) : items).length === 0 ? (
        <div class="empty"><h2>Nothing here yet</h2><p>Upload some to use them on your pages.</p></div>
      ) : (
        <GridPages items={kind ? items.filter((i) => i.kind === kind) : items} class="library__grid" label="Images" reset={kind}>
          {(shown) => shown.map((item) => (
            <li key={item.id} role="option" aria-selected={item.id === selected} tabIndex={0}
                class={`library__item${item.id === selected ? ' is-selected' : ''}`}
                onClick={() => onSelect?.(item)} onDblClick={() => onPick?.(item)}
                onKeyDown={(e) => { if (e.key === 'Enter') (onPick ?? onSelect)?.(item); if (e.key === ' ') { e.preventDefault(); onSelect?.(item); } }}>
              {item.kind === 'image' ? (
                <img src={api.mediaUrl(siteId, item.variants[0]?.path ?? item.path)} alt="" loading="lazy" />
              ) : (
                <span class={`library__file library__file--${item.kind}`} aria-hidden="true">{item.kind === 'video' ? '▶' : 'PDF'}</span>
              )}
              <span class="library__name">{item.name}</span>
              <span class="library__meta">
                {item.kind === 'image' ? `${item.width} × ${item.height} · ` : item.pages ? `${item.pages} pages · ` : ''}
                {formatSize(item.size)}{item.kind === 'image' && !item.alt ? ' · no description' : ''}
              </span>
            </li>
          ))}
        </GridPages>
      )}
    </div>
  );
}
