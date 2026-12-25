/** Choosing an image for a field: the media library in a dialog. */

import { useEffect, useRef, useState } from 'preact/hooks';
import type { MediaItem } from '../api';
import { Library, useMedia } from './Library';

export function MediaPicker({ siteId, current, onPick, onClose, kind = 'image', title }: {
  siteId: string; current: string; onPick: (item: MediaItem) => void; onClose: () => void; kind?: 'image' | 'video' | 'file'; title?: string;
}) {
  const noun = kind === 'file' ? 'file' : kind === 'video' ? 'video' : 'image';
  const heading = title ?? `Choose ${noun === 'image' ? 'an' : 'a'} ${noun}`;
  const dialog = useRef<HTMLDialogElement>(null);
  const media = useMedia(siteId);
  const { items, error } = media;
  const [selected, setSelected] = useState<MediaItem | null>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  useEffect(() => {
    if (items && !selected) setSelected(items.find((i) => i.path === current) ?? null);
  }, [items]);
  return (
    <dialog ref={dialog} class="modal modal--wide" onClose={onClose} aria-label={heading}>
      <div class="modal__head">
        <h2>{heading}</h2>
        <button type="button" class="icon-btn" aria-label="Close" onClick={() => dialog.current?.close()}>✕</button>
      </div>
      <div class="modal__body">
        {error && <p class="notice notice--error">{error}</p>}
        {items && <Library siteId={siteId} kind={kind} media={media} start={items.find((i) => i.path === current)?.folder} selected={selected?.id}
                           onSelect={setSelected} onPick={(item) => { onPick(item); dialog.current?.close(); }} />}
      </div>
      <div class="modal__foot">
        <span class="muted small">{selected ? selected.name : 'Nothing selected'}</span>
        <button type="button" class="btn" onClick={() => dialog.current?.close()}>Cancel</button>
        <button type="button" class="btn btn--primary" disabled={!selected}
                onClick={() => { if (selected) { onPick(selected); dialog.current?.close(); } }}>Use this {noun}</button>
      </div>
    </dialog>
  );
}
