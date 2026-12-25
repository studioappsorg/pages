/** The Media screen: the site's images, their descriptions, and where they're used. */

import { useEffect, useState } from 'preact/hooks';
import { api, type MediaFolder, type MediaItem } from '../api';
import { DarkVersion, useDarkImages, type DarkImages } from '../media/DarkVersion';
import { FolderSelect, formatSize, Library, useMedia } from '../media/Library';
import { useCurrentSite } from '../site';
import { describe, Notice } from '../ui';

export function Media() {
  const { siteId, error: siteError } = useCurrentSite();
  const media = useMedia(siteId);
  const { items, setItems, error } = media;
  const [selected, setSelected] = useState<MediaItem | null>(null);
  const dark = useDarkImages(siteId);
  if (siteError || error) return <div class="screen"><Notice tone="error">{siteError ?? error}</Notice></div>;
  return (
    <div class="screen">
      <div class="page-header">
        <div>
          <h1>Media</h1>
          <p class="muted">Images, PDFs and videos for your pages. Images are resized and stripped of camera and location details.</p>
        </div>
      </div>
      <div class="media-screen">
        {siteId && items && (
          <Library siteId={siteId} media={media} selected={selected?.id} onSelect={setSelected} />
        )}
        {siteId && selected && (
          <Details key={selected.id} siteId={siteId} item={selected} folders={media.folders} dark={dark}
                   onChange={(item) => { setSelected(item); setItems((items ?? []).map((i) => (i.id === item.id ? item : i))); }}
                   onDeleted={() => { setItems((items ?? []).filter((i) => i.id !== selected.id)); setSelected(null); }} />
        )}
      </div>
    </div>
  );
}

function Details({ siteId, item, folders, dark, onChange, onDeleted }: {
  siteId: string; item: MediaItem; folders: MediaFolder[]; dark?: DarkImages; onChange: (item: MediaItem) => void; onDeleted: () => void;
}) {
  const [alt, setAlt] = useState(item.alt);
  const [name, setName] = useState(item.name);
  const [usage, setUsage] = useState<{ id: string; title: string; slug: string }[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    api.mediaUsage(siteId, item.id).then(setUsage, () => setUsage([]));
  }, [item.id]);

  const save = async () => {
    setError(null);
    try {
      onChange(await api.updateMedia(siteId, item.id, { alt, name }));
      setSaved(true);
      setTimeout(() => setSaved(false), 1500);
    } catch (e) {
      setError(describe(e));
    }
  };
  const move = async (folder: string | null) => {
    setError(null);
    try {
      onChange(await api.updateMedia(siteId, item.id, { folder: folder ?? '' }));
    } catch (e) {
      setError(describe(e));
    }
  };
  const remove = async () => {
    const where = usage?.length ? `\n\nIt's used on: ${usage.map((u) => u.title).join(', ')}. Those places will show no image.` : '';
    if (!confirm(`Delete ${item.name}?${where}`)) return;
    try {
      await api.deleteMedia(siteId, item.id);
      onDeleted();
    } catch (e) {
      setError(describe(e));
    }
  };

  return (
    <aside class="card media-details" aria-label="Image details">
      {item.kind === 'image' && <img src={api.mediaUrl(siteId, item.variants.at(-1)?.path ?? item.path)} alt="" />}
      {item.kind === 'video' && <video src={api.mediaUrl(siteId, item.path)} controls muted />}
      <dl class="media-details__facts">
        <dt>Size</dt>
        <dd>{item.kind === 'image' ? `${item.width} × ${item.height} px · ` : item.pages ? `${item.pages} pages · ` : ''}{formatSize(item.size)}</dd>
        {item.kind === 'image' && <><dt>Copies</dt><dd>{item.variants.length ? item.variants.map((v) => `${v.width}`).join(', ') + ' px wide' : 'none needed'}</dd></>}
        {item.kind !== 'image' && <><dt>File</dt><dd><a href={api.mediaUrl(siteId, item.path)} target="_blank" rel="noopener">Open ↗</a></dd></>}
      </dl>
      {error && <Notice tone="error">{error}</Notice>}
      <label class="field">
        <span>Name</span>
        <input value={name} onInput={(e) => setName(e.currentTarget.value)} />
      </label>
      {dark && item.kind === 'image' && (
        <DarkVersion siteId={siteId} image={item.path} dark={dark} base={api.mediaUrl(siteId, '').replace(/\/$/, '')} label={item.name} />
      )}
      {folders.length > 0 && <FolderSelect folders={folders} value={item.folder} onValue={(f) => void move(f)} label="Folder" />}
      <div class="field">
        <label for="media-alt">Description</label>
        <textarea id="media-alt" rows={3} value={alt} maxLength={300} aria-describedby="media-alt-hint"
                  onInput={(e) => setAlt(e.currentTarget.value)} />
        <small class="hint" id="media-alt-hint">
          What the image shows, for people who can't see it. Used wherever a section leaves its own description blank.
        </small>
      </div>
      <div class="actions">
        <button type="button" class="btn btn--primary" onClick={() => void save()}>{saved ? 'Saved' : 'Save'}</button>
        <button type="button" class="btn btn--danger" onClick={() => void remove()}>Delete</button>
      </div>
      <div>
        <h3 class="panel-title">Used on</h3>
        {usage === null ? <p class="muted small">Checking…</p> : usage.length === 0 ? (
          <p class="muted small">Not used yet.</p>
        ) : (
          <ul class="usage">{usage.map((u) => <li key={u.id || u.title}>{u.title} <span class="muted">{u.slug}</span></li>)}</ul>
        )}
      </div>
    </aside>
  );
}
