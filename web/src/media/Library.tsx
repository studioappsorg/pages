/**
 * The media library grid with uploading (button or drag and drop). Used by the Media screen and,
 * in picking mode, by image fields.
 */

import { useEffect, useRef, useState } from 'preact/hooks';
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

export function Library({ siteId, items, onItems, selected, onSelect, onPick }: {
  siteId: string;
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
        <button type="button" class="btn btn--primary" onClick={() => input.current?.click()}>Upload images</button>
        <span class="muted small">
          {busy ? `Uploading ${busy}…` : 'or drop them here. JPEG, PNG, WebP, GIF or AVIF, up to 20 MB.'}
        </span>
        <input ref={input} type="file" accept="image/jpeg,image/png,image/webp,image/gif,image/avif" multiple hidden
               onChange={(e) => { if (e.currentTarget.files) void upload(e.currentTarget.files); e.currentTarget.value = ''; }} />
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      {items.length === 0 ? (
        <div class="empty"><h2>No images yet</h2><p>Upload some to use them on your pages.</p></div>
      ) : (
        <ul class="library__grid" role="listbox" aria-label="Images">
          {items.map((item) => (
            <li key={item.id} role="option" aria-selected={item.id === selected} tabIndex={0}
                class={`library__item${item.id === selected ? ' is-selected' : ''}`}
                onClick={() => onSelect?.(item)} onDblClick={() => onPick?.(item)}
                onKeyDown={(e) => { if (e.key === 'Enter') (onPick ?? onSelect)?.(item); if (e.key === ' ') { e.preventDefault(); onSelect?.(item); } }}>
              <img src={api.mediaUrl(siteId, item.variants[0]?.path ?? item.path)} alt="" loading="lazy" />
              <span class="library__name">{item.name}</span>
              <span class="library__meta">{item.width} × {item.height} · {formatSize(item.size)}{item.alt ? '' : ' · no description'}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
