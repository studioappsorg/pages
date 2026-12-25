/**
 * The media library grid with uploading (button or drag and drop). Used by the Media screen and,
 * in picking mode, by image fields. Folders come first: click one to open it, and drag a file onto
 * one (or onto the path above the grid) to move it. Moving never changes a file's address.
 */

import { useEffect, useRef, useState } from 'preact/hooks';
import { Modal } from '@studioapps/ui';
import { GridPages } from '../parts';
import { api, type MediaFolder, type MediaItem } from '../api';
import { FolderIcon } from '../icons';
import { can, useCurrentSite } from '../site';
import { describe, Notice } from '../ui';

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export interface Media {
  items: MediaItem[] | null;
  folders: MediaFolder[];
  setItems: (items: MediaItem[]) => void;
  /** Read both again (a folder was moved or deleted). */
  reload: () => Promise<void>;
  error: string | null;
}

export function useMedia(siteId: string | null): Media {
  const [items, setItems] = useState<MediaItem[] | null>(null);
  const [folders, setFolders] = useState<MediaFolder[]>([]);
  const [error, setError] = useState<string | null>(null);
  const reload = async () => {
    if (!siteId) return;
    try {
      const [files, inside] = await Promise.all([api.media(siteId), api.mediaFolders(siteId)]);
      setFolders(inside);
      setItems(files);
    } catch (e) {
      setError(describe(e));
    }
  };
  useEffect(() => { void reload(); }, [siteId]);
  return { items, folders, setItems, reload, error };
}

/** The folders from the top down to this one. */
export function folderPath(folders: MediaFolder[], id: string | null): MediaFolder[] {
  const path: MediaFolder[] = [];
  let at = folders.find((f) => f.id === id);
  while (at && !path.includes(at)) {
    path.unshift(at);
    const { parent } = at;
    at = folders.find((f) => f.id === parent);
  }
  return path;
}

/** Choosing a folder, each by its whole path. `without` leaves out one and what's in it. */
export function FolderSelect({ folders, value, onValue, without, label }: {
  folders: MediaFolder[]; value: string | null; onValue: (id: string | null) => void; without?: string; label: string;
}) {
  const choices = folders.map((f) => ({ id: f.id, path: folderPath(folders, f.id) }))
    .filter((c) => !c.path.some((f) => f.id === without))
    .map((c) => ({ id: c.id, name: c.path.map((f) => f.name).join(' / ') }))
    .sort((a, b) => a.name.localeCompare(b.name));
  return (
    <label class="field">
      <span>{label}</span>
      <select value={value ?? ''} onChange={(e) => onValue(e.currentTarget.value || null)}>
        <option value="">Media (not in a folder)</option>
        {choices.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
      </select>
    </label>
  );
}

const DRAG = 'application/x-pages-media';

const ACCEPT: Record<string, string> = {
  image: 'image/jpeg,image/png,image/webp,image/gif,image/avif',
  video: 'video/mp4,video/webm',
  file: 'application/pdf',
};

export function Library({ siteId, media, start = null, selected, onSelect, onPick, kind }: {
  siteId: string;
  /** Show (and accept) only this kind. */
  kind?: 'image' | 'video' | 'file';
  media: Media;
  /** The folder to open in. */
  start?: string | null;
  selected?: string | null;
  onSelect?: (item: MediaItem) => void;
  /** Picking mode: double-click (or Enter) chooses. */
  onPick?: (item: MediaItem) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [over, setOver] = useState(false);
  const [target, setTarget] = useState<string | null>(null); // the folder something is held over
  const [at, setAt] = useState<string | null>(start);
  const [editing, setEditing] = useState<'new' | 'edit' | null>(null);
  const { edit } = can(useCurrentSite().role);
  const { folders } = media;
  const items = (media.items ?? []).filter((i) => !kind || i.kind === kind);
  const path = folderPath(folders, at);
  const here = path.at(-1) ?? null;
  const shownFolders = folders.filter((f) => f.parent === (here?.id ?? null));
  const shownItems = items.filter((i) => (i.folder ?? null) === (here?.id ?? null));
  const count = (folder: MediaFolder) => items.filter((i) => folderPath(folders, i.folder).includes(folder)).length;

  const upload = async (files: FileList | File[], into: string | null = here?.id ?? null) => {
    setError(null);
    const list = [...files];
    setBusy((n) => n + list.length);
    let added: MediaItem[] = [];
    for (const file of list) {
      try {
        added = [await api.upload(siteId, file, '', into), ...added];
      } catch (e) {
        setError(`${file.name}: ${describe(e)}`);
      } finally {
        setBusy((n) => n - 1);
      }
    }
    if (added.length) {
      media.setItems([...added, ...(media.items ?? [])]);
      onSelect?.(added[0]!);
    }
  };

  const move = async (id: string, to: string | null) => {
    setError(null);
    try {
      const moved = await api.updateMedia(siteId, id, { folder: to ?? '' });
      media.setItems((media.items ?? []).map((i) => (i.id === id ? moved : i)));
      if (selected === id) onSelect?.(moved);
    } catch (e) {
      setError(describe(e));
    }
  };

  /** A folder, or a step of the path, that files can be dropped on. */
  const dropOn = (to: string | null) => ({
    onDragOver: (e: DragEvent) => {
      const types = e.dataTransfer?.types;
      if (!types?.includes('Files') && !(edit && types?.includes(DRAG))) return;
      e.preventDefault();
      e.stopPropagation();
      setOver(false);
      setTarget(to ?? 'top');
    },
    onDragLeave: () => setTarget(null),
    onDrop: (e: DragEvent) => {
      e.preventDefault();
      e.stopPropagation();
      setOver(false);
      setTarget(null);
      const id = e.dataTransfer?.getData(DRAG);
      if (id) void move(id, to);
      else if (e.dataTransfer?.files.length) void upload(e.dataTransfer.files, to);
    },
  });

  return (
    <div class={`media-library${over ? ' is-over' : ''}`}
         onDragOver={(e) => { if (e.dataTransfer?.types.includes('Files')) { e.preventDefault(); setOver(true); } }}
         onDragLeave={(e) => { if (e.currentTarget === e.target) setOver(false); }}
         onDrop={(e) => { e.preventDefault(); setOver(false); if (e.dataTransfer?.files.length) void upload(e.dataTransfer.files); }}>
      <div class="library__bar">
        <button type="button" class="btn btn--primary" onClick={() => input.current?.click()}>
          Upload {kind === 'file' ? 'files' : kind === 'video' ? 'videos' : kind === 'image' ? 'images' : ''}
        </button>
        {edit && <button type="button" class="btn" onClick={() => setEditing('new')}>New folder</button>}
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
      {here && (
        <div class="library__path">
          <nav aria-label="Folder">
            <button type="button" class={`link-btn${target === 'top' ? ' is-over' : ''}`} onClick={() => setAt(null)} {...dropOn(null)}>Media</button>
            {path.map((f) => (
              <span key={f.id}> / {f === here ? <strong aria-current="true">{f.name}</strong> : (
                <button type="button" class={`link-btn${target === f.id ? ' is-over' : ''}`} onClick={() => setAt(f.id)} {...dropOn(f.id)}>{f.name}</button>
              )}</span>
            ))}
          </nav>
          {edit && <button type="button" class="btn btn--small" onClick={() => setEditing('edit')}>Edit folder</button>}
        </div>
      )}
      {editing && (
        <FolderDialog siteId={siteId} folders={folders} folder={editing === 'edit' ? here : null} parent={here?.id ?? null}
                      onClose={() => setEditing(null)}
                      onDone={(next) => { setEditing(null); setAt(next); void media.reload(); }} />
      )}
      {shownItems.length + shownFolders.length === 0 ? (
        <div class="empty">
          <h2>{here ? 'This folder is empty' : 'Nothing here yet'}</h2>
          <p>{here ? 'Upload into it, or drag files here from another folder.' : 'Upload some to use them on your pages.'}</p>
        </div>
      ) : (
        <GridPages<MediaFolder | MediaItem> items={[...shownFolders, ...shownItems]} class="library__grid" label="Files" reset={`${kind} ${here?.id}`}>
          {(shown) => shown.map((item) => (!('path' in item) ? (
            <li key={item.id} role="option" aria-selected={false} aria-label={`Folder: ${item.name}`} tabIndex={0}
                class={`library__item library__item--folder${target === item.id ? ' is-over' : ''}`}
                onClick={() => setAt(item.id)} {...dropOn(item.id)}
                onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setAt(item.id); } }}>
              <span class="library__file library__file--folder" aria-hidden="true"><FolderIcon /></span>
              <span class="library__name">{item.name}</span>
              <span class="library__meta">{count(item) === 1 ? '1 file' : `${count(item) || 'No'} files`}</span>
            </li>
          ) : (
            <li key={item.id} role="option" aria-selected={item.id === selected} tabIndex={0}
                draggable={edit} onDragStart={(e) => e.dataTransfer?.setData(DRAG, item.id)}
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
          )))}
        </GridPages>
      )}
    </div>
  );
}

/** A new folder, or an existing one's name and place. Deleting one keeps the files in it. */
function FolderDialog({ siteId, folders, folder, parent, onClose, onDone }: {
  siteId: string; folders: MediaFolder[]; folder: MediaFolder | null; parent: string | null;
  onClose: () => void;
  /** Saved: the folder to show now. */
  onDone: (show: string | null) => void;
}) {
  const [name, setName] = useState(folder?.name ?? '');
  const [inside, setInside] = useState<string | null>(folder ? folder.parent : parent);
  const [error, setError] = useState<string | null>(null);
  const run = async (work: () => Promise<string | null>) => {
    setError(null);
    try {
      onDone(await work());
    } catch (e) {
      setError(describe(e));
    }
  };
  const save = () => run(async () => (folder
    ? (await api.updateMediaFolder(siteId, folder.id, { name, parent: inside ?? '' })).id
    : (await api.createMediaFolder(siteId, name, inside)).id));
  const remove = () => run(async () => {
    await api.deleteMediaFolder(siteId, folder!.id);
    return folder!.parent;
  });
  return (
    <Modal title={folder ? 'Edit folder' : 'New folder'} onClose={onClose}>
      <form onSubmit={(e) => { e.preventDefault(); void save(); }}>
        <div class="ui-modal__body folder-form">
          {error && <Notice tone="error">{error}</Notice>}
          <label class="field">
            <span>Name</span>
            <input value={name} maxLength={80} required autoFocus onInput={(e) => setName(e.currentTarget.value)} />
          </label>
          {folders.length > (folder ? 1 : 0) && (
            <FolderSelect folders={folders} value={inside} onValue={setInside} without={folder?.id} label="Inside" />
          )}
          {folder && <p class="hint">Deleting a folder keeps its files: they move to the folder above. Moving files never changes your pages.</p>}
        </div>
        <div class="ui-modal__foot">
          {folder && <button type="button" class="btn btn--danger" onClick={() => void remove()}>Delete folder</button>}
          <button type="button" class="btn" onClick={onClose}>Cancel</button>
          <button type="submit" class="btn btn--primary">{folder ? 'Save' : 'Create'}</button>
        </div>
      </form>
    </Modal>
  );
}
