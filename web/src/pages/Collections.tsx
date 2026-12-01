/**
 * Collections: blog posts, guides, release notes and your own kinds of item.
 *
 *   ┌ collections ┐┌ items ──────────────┐┌ item editor ─────────┐┌ preview ┐
 *
 * An item's fields save themselves a moment after you stop typing; the preview follows as you type.
 * Publishing, the date and the address save as soon as they change.
 */

import { useEffect, useMemo, useRef, useState } from 'preact/hooks';
import { api, type CollectionInfo, type Field, type Item, type PageSummary, type Values } from '../api';
import { History, HoldBack } from '../editor/History';
import { SectionFields } from '../editor/Fields';
import { navigate, onLeave } from '../router';
import { useSession } from '../session';
import { can, useCurrentSite } from '../site';
import { BASE } from '../studio';
import { describe, humanise, Notice } from '../ui';

const PRESETS: [string, string, string][] = [
  ['blog', 'Blog', 'Posts with a cover, category, tags and an article. Includes an RSS feed.'],
  ['guides', 'Guides', 'Downloads (PDFs) grouped by category, with page counts and download counts.'],
  ['releases', 'Releases', 'Release notes on a timeline, newest first, with a feed.'],
  ['custom', 'Something else', 'Start with a title and text, then add your own fields.'],
];

const SAVE_DELAY = 700;

function localInput(iso: string | null): string {
  if (!iso) return '';
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function shortDate(iso: string | null): string {
  return iso ? new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '';
}

export function Collections({ collectionId, itemId }: { collectionId?: string; itemId?: string }) {
  const { siteId, role } = useCurrentSite();
  const owner = can(role).manage; // setting up collections is the site's managers' (0.20)
  const [collections, setCollections] = useState<CollectionInfo[] | null>(null);
  const [items, setItems] = useState<Item[] | null>(null);
  const [pages, setPages] = useState<PageSummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [settings, setSettings] = useState(false);
  const [query, setQuery] = useState('');

  const reloadCollections = () => siteId && api.collections(siteId).then(setCollections, (e) => setError(describe(e)));
  useEffect(() => {
    if (!siteId) return;
    void reloadCollections();
    api.pages(siteId).then(setPages, () => setPages([]));
  }, [siteId]);
  useEffect(() => {
    if (!collectionId && collections?.length) navigate(`/collections/${collections[0]!.id}`, { replace: true });
  }, [collectionId, collections]);
  useEffect(() => {
    setItems(null);
    setSettings(false);
    if (siteId && collectionId) api.items(siteId, collectionId).then(setItems, (e) => setError(describe(e)));
  }, [siteId, collectionId]);

  const collection = collections?.find((c) => c.id === collectionId);
  const item = items?.find((i) => i.id === itemId);
  const [restores, setRestores] = useState(0);
  /** A blog's items are posts. */
  const noun = collection?.preset === 'blog' ? { one: 'post', many: 'posts' } : { one: 'item', many: 'items' };
  const shown = (items ?? []).filter((i) => !query || String(i.values.title ?? '').toLowerCase().includes(query.toLowerCase()));
  const hasFiles = collection?.fields.some((f) => f.type === 'file');

  const newItem = async () => {
    if (!siteId || !collection) return;
    try {
      const created = await api.createItem(siteId, collection.id, { title: `New ${humanise(collection.name).replace(/s$/, '').toLowerCase()}` });
      setItems([created, ...(items ?? [])]);
      void reloadCollections();
      navigate(`/collections/${collection.id}/${created.id}`);
    } catch (e) {
      setError(describe(e));
    }
  };

  return (
    <div class="collections">
      <aside class="collections__list" aria-label="Collections">
        <h2 class="panel-title">Collections</h2>
        <ul class="page-list">
          {(collections ?? []).map((c) => (
            <li key={c.id}>
              <button type="button" class={`page-list__item${c.id === collectionId ? ' is-active' : ''}`}
                      aria-current={c.id === collectionId ? 'page' : undefined} onClick={() => navigate(`/collections/${c.id}`)}>
                <span class="page-list__title">{c.name}</span>
                <span class="page-list__meta">{c.path} · {c.published ?? 0}/{c.items ?? 0} published</span>
              </button>
            </li>
          ))}
        </ul>
        {collections && !collections.length && <p class="muted small">No collections yet.</p>}
        {owner && <button type="button" class="btn btn--block" onClick={() => setCreating(true)}>New collection</button>}
      </aside>

      <section class="collections__items" aria-label={collection ? collection.name : 'Items'}>
        {error && <Notice tone="error">{error}</Notice>}
        {collection && (
          <>
            <div class="collections__head">
              <h1>{collection.name}</h1>
              <div class="actions">
                {owner && <button type="button" class="btn btn--small" onClick={() => setSettings(!settings)} aria-pressed={settings}>Settings</button>}
                <button type="button" class="btn btn--small btn--primary" onClick={() => void newItem()}>New {noun.one}</button>
              </div>
            </div>
            {settings ? (
              <CollectionSettings siteId={siteId!} collection={collection} pages={pages}
                                  onSaved={(c) => setCollections((collections ?? []).map((x) => (x.id === c.id ? { ...x, ...c } : x)))}
                                  onDeleted={() => { navigate('/collections'); void reloadCollections(); }} />
            ) : (
              <>
                <input class="search search--block" type="search" placeholder="Search" aria-label={`Search ${collection.name}`}
                       value={query} onInput={(e) => setQuery(e.currentTarget.value)} />
                <ul class="item-list">
                  {shown.map((i) => (
                    <li key={i.id}>
                      <button type="button" class={`item-row${i.id === itemId ? ' is-active' : ''}`}
                              onClick={() => navigate(`/collections/${collection.id}/${i.id}`)}>
                        <span class="item-row__title">{String(i.values.title ?? 'Untitled')}</span>
                        <span class="item-row__meta">
                          <span class={`status status--${i.status === 'published' && i.published_at && new Date(i.published_at) > new Date() ? 'scheduled' : i.status}`}>
                            {i.status === 'published' && i.published_at && new Date(i.published_at) > new Date() ? 'Scheduled' : humanise(i.status)}
                          </span>
                          {shortDate(i.published_at)}
                          {i.hold && <span class="badge badge--hold">Held back</span>}
                          {hasFiles && <span>· {i.downloads} downloads</span>}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
                {items && !items.length && <p class="muted small">Nothing here yet. Press New {noun.one} to write the first one.</p>}
              </>
            )}
          </>
        )}
      </section>

      {siteId && collection && item && !settings ? (
        <ItemEditor key={`${item.id}:${restores}`} siteId={siteId} collection={collection} item={item} pages={pages} noun={noun}
                    onRestored={() => {
                      if (siteId && collectionId) void api.items(siteId, collectionId).then((list) => { setItems(list); setRestores((n) => n + 1); });
                    }}
                    onChange={(changed) => {
                      if (changed.status !== item.status) void reloadCollections();
                      setItems((list) => (list ?? []).map((i) => (i.id === changed.id ? changed : i)));
                    }}
                    onDeleted={() => { setItems((items ?? []).filter((i) => i.id !== item.id)); navigate(`/collections/${collection.id}`); void reloadCollections(); }} />
      ) : (
        <div class="collections__empty muted">{collection && !settings ? `Choose a ${noun.one}, or press New ${noun.one}.` : ''}</div>
      )}

      {creating && siteId && (
        <NewCollection siteId={siteId} onClose={() => setCreating(false)}
                       onCreated={(c) => { setCreating(false); void reloadCollections(); navigate(`/collections/${c.id}`); }} />
      )}
    </div>
  );
}

// --------------------------------------------------------------------------- item editor

function ItemEditor({ siteId, collection, item, pages, onChange, onDeleted, onRestored, noun }: {
  siteId: string; collection: CollectionInfo; item: Item; pages: PageSummary[];
  onChange: (item: Item) => void; onDeleted: () => void; onRestored: () => void; noun: { one: string; many: string };
}) {
  const [values, setValues] = useState<Values>(item.values);
  const [slug, setSlug] = useState(item.slug);
  const [status, setStatus] = useState(item.status);  // shown at once; the server confirms
  const { role } = useCurrentSite();
  const { user } = useSession();
  // Authors write their own posts, and an editor publishes them (0.20).
  const author = role === 'author';
  const notMine = author && item.createdBy !== user.id;
  useEffect(() => setSlug(item.slug), [item.slug]);
  const [save, setSave] = useState<'saved' | 'saving' | 'unsaved' | 'error'>('saved');
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pending = useRef<Values | null>(null);
  const frame = useRef<HTMLIFrameElement>(null);
  const scroll = useRef(0);

  const flush = async () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
    const next = pending.current;
    if (!next) return;
    pending.current = null;
    setSave('saving');
    try {
      onChange(await api.updateItem(siteId, item.id, { values: next }));
      setSave(pending.current ? 'unsaved' : 'saved');
    } catch (e) {
      setSave('error');
      setError(describe(e));
    }
  };
  useEffect(() => onLeave(flush), [item.id]);
  useEffect(() => () => void flush(), []);

  const edit = (v: Values) => {
    setValues(v);
    pending.current = v;
    setSave('unsaved');
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => void flush(), SAVE_DELAY);
  };

  const change = async (changes: Parameters<typeof api.updateItem>[2]) => {
    setError(null);
    await flush();
    try {
      const updated = await api.updateItem(siteId, item.id, changes);
      setStatus(updated.status);
      onChange(updated);
    } catch (e) {
      setError(describe(e));
      setSlug(item.slug);
      setStatus(item.status);
    }
  };

  // Preview, a moment after typing stops.
  useEffect(() => {
    const t = setTimeout(() => {
      api.previewItem(siteId, { collection: collection.id, values, slug, published_at: item.published_at, item_id: item.id })
        .then((html) => {
          if (!frame.current) return;
          scroll.current = frame.current.contentWindow?.scrollY ?? 0;
          frame.current.srcdoc = html;
        }, () => undefined);
    }, 200);
    return () => clearTimeout(t);
  }, [values, slug, item.published_at]);

  const remove = async () => {
    if (!confirm(`Delete "${String(values.title ?? `this ${noun.one}`)}"? This can't be undone.`)) return;
    pending.current = null;
    try {
      await api.deleteItem(siteId, item.id);
      onDeleted();
    } catch (e) {
      setError(describe(e));
    }
  };

  const scheduled = status === 'published' && item.published_at && new Date(item.published_at) > new Date();
  const url = api.siteUrl(siteId, `${collection.path}/${item.slug}`);
  const component = { id: 'item', version: '1', name: collection.name, category: '', icon: '', variants: [], variations: [], source: 'core',
                      placement: 'main' as const, fields: collection.fields };
  return (
    <>
      <section class="item-editor" aria-label={noun.one === 'post' ? 'Post' : 'Item'}>
        <div class="item-editor__bar">
          <span class={`save-state save-state--${save}`} role="status">
            {{ saved: 'All changes saved', saving: 'Saving…', unsaved: 'Unsaved changes', error: "Couldn't save" }[save]}
          </span>
          <div class="actions">
            <a class="btn btn--small" href={url} target="_blank" rel="noopener">Open ↗</a>
            <button type="button" class="btn btn--small btn--danger" onClick={() => void remove()}>Delete</button>
          </div>
        </div>
        <div class="editor__scroll">
          {error && <Notice tone="error">{error}</Notice>}
          {notMine && <Notice tone="info">Someone else wrote this {noun.one}: you can read it, and change your own.</Notice>}
          <div class="publish-box">
            {author ? (
              <p class="muted small">{status === 'published' ? 'Published.' : `A draft. When it's ready, let an editor know: they publish it.`}</p>
            ) : (<>
            <label class="check">
              <input type="checkbox" checked={status === 'published'}
                     onChange={(e) => {
                       const next = e.currentTarget.checked ? 'published' : 'draft';
                       setStatus(next);
                       void change({ status: next });
                     }} />
              <span>Published{scheduled ? ' (scheduled)' : ''}
                <small class="muted">{status === 'published' ? (scheduled ? 'Shows from the date below.' : 'Visible on the site.') : 'A draft: only you can see it.'}</small>
              </span>
            </label>
            <label class="field">
              <span>Date</span>
              <input type="datetime-local" value={localInput(item.published_at)}
                     onChange={(e) => {
                       const v = e.currentTarget.value;
                       void change(v ? { published_at: new Date(v).toISOString() } : { clear_date: true });
                     }} />
            </label>
            </>)}
            <div class="field">
              <label for="item-slug">Address</label>
              <div class="slug-input">
                <span class="muted">{collection.path}/</span>
                <input id="item-slug" value={slug} spellcheck={false} onInput={(e) => setSlug(e.currentTarget.value)}
                       onBlur={() => slug !== item.slug && void change({ slug })} />
              </div>
            </div>
            {collection.fields.some((f) => f.type === 'file') && <p class="muted small">{item.downloads} downloads so far.</p>}
            {status === 'published' && (
              <HoldBack siteId={siteId} kind="items" id={item.id} live={item.live} hold={item.hold}
                        onChange={(hold) => onChange({ ...item, hold })} />
            )}
          </div>
          <SectionFields component={component} ctx={{ siteId, base: `${BASE}/site/${siteId}`, assets: [], pages, colors: [] }}
                         section={{ id: item.id, page_id: '', component: 'item', variant: null, values }}
                         onValues={edit} onVariant={() => undefined} />
          <History siteId={siteId} kind="items" id={item.id} reloadKey={item.updated_at}
                   beforeRestore={flush} onRestored={onRestored} />
        </div>
      </section>
      <section class="item-preview" aria-label="Preview">
        <iframe ref={frame} class="preview-frame" title="Item preview" sandbox="allow-same-origin"
                onLoad={() => frame.current?.contentWindow?.scrollTo(0, scroll.current)} />
      </section>
    </>
  );
}

// --------------------------------------------------------------------------- settings and new

const FIELD_TYPES: [Field['type'], string][] = [
  ['text', 'Text'], ['markdown', 'Formatted text'], ['image', 'Image'], ['video', 'Video'], ['file', 'File (PDF)'],
  ['link', 'Link'], ['tags', 'Tags'], ['number', 'Number'], ['date', 'Date'], ['toggle', 'Yes / no'],
];

function CollectionSettings({ siteId, collection, pages, onSaved, onDeleted }: {
  siteId: string; collection: CollectionInfo; pages: PageSummary[];
  onSaved: (c: CollectionInfo) => void; onDeleted: () => void;
}) {
  const [name, setName] = useState(collection.name);
  const [path, setPath] = useState(collection.path);
  const [sort, setSort] = useState(collection.sort);
  const [feed, setFeed] = useState(collection.feed);
  const [fields, setFields] = useState<Field[]>(collection.fields);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const itemPage = useMemo(() => pages.find((p) => p.id === collection.itemPage), [pages, collection.itemPage]);

  const saveAll = async () => {
    setError(null);
    try {
      onSaved(await api.updateCollection(siteId, collection.id, { name, path, sort, feed, fields }));
      setDone(true);
      setTimeout(() => setDone(false), 1600);
    } catch (e) {
      setError(describe(e));
    }
  };
  const setField = (i: number, f: Field) => setFields(fields.map((x, j) => (j === i ? f : x)));
  return (
    <div class="fields collection-settings">
      {error && <Notice tone="error">{error}</Notice>}
      <div class="form-grid">
        <label class="field"><span>Name</span><input value={name} onInput={(e) => setName(e.currentTarget.value)} /></label>
        <label class="field"><span>Address</span><input value={path} spellcheck={false} onInput={(e) => setPath(e.currentTarget.value)} /></label>
      </div>
      <label class="field">
        <span>Order</span>
        <select value={sort} onChange={(e) => setSort(e.currentTarget.value as CollectionInfo['sort'])}>
          <option value="-date">Newest first</option><option value="date">Oldest first</option>
          <option value="title">Title, A to Z</option><option value="-title">Title, Z to A</option>
        </select>
      </label>
      <label class="check"><input type="checkbox" checked={feed} onChange={(e) => setFeed(e.currentTarget.checked)} />
        <span>RSS feed<small class="muted">At {path}/feed.xml</small></span></label>
      {itemPage && (
        <p class="muted small">Each item's page is laid out by <a href={`/pages/${siteId}/${itemPage.id}`}
          onClick={(e) => { e.preventDefault(); navigate(`/pages/${siteId}/${itemPage.id}`); }}>{itemPage.title}</a>.</p>
      )}
      <fieldset class="list-input">
        <legend>Fields</legend>
        {fields.map((f, i) => (
          <div key={i} class="schema-row">
            <label class="field"><span>Label</span>
              <input value={f.label ?? ''} onInput={(e) => setField(i, { ...f, label: e.currentTarget.value })} /></label>
            <label class="field"><span>Key</span>
              <input value={f.key} spellcheck={false} disabled={f.key === 'title'} onInput={(e) => setField(i, { ...f, key: e.currentTarget.value })} /></label>
            <label class="field"><span>Type</span>
              <select value={f.type} disabled={f.key === 'title'} onChange={(e) => setField(i, { ...f, type: e.currentTarget.value as Field['type'] })}>
                {[...new Set([f.type, ...FIELD_TYPES.map(([t]) => t)])].map((t) => (
                  <option key={t} value={t}>{FIELD_TYPES.find(([x]) => x === t)?.[1] ?? humanise(t)}</option>
                ))}
              </select></label>
            <button type="button" class="icon-btn icon-btn--danger" aria-label={`Remove ${f.label ?? f.key}`} disabled={f.key === 'title'}
                    onClick={() => setFields(fields.filter((_, j) => j !== i))}>✕</button>
          </div>
        ))}
        <button type="button" class="btn btn--small" onClick={() => setFields([...fields, { key: `field${fields.length + 1}`, type: 'text', label: 'New field' }])}>
          Add a field
        </button>
      </fieldset>
      <div class="save-bar">
        <button type="button" class="btn btn--primary" onClick={() => void saveAll()}>Save</button>
        <span class="muted small" role="status">{done ? 'Saved.' : ''}</span>
        <button type="button" class="btn btn--danger" style={{ marginLeft: 'auto' }}
                onClick={() => {
                  if (!confirm(`Delete ${collection.name} and all its items? Its pages stay; delete them from Pages if you don't need them.`)) return;
                  api.deleteCollection(siteId, collection.id).then(onDeleted, (e) => setError(describe(e)));
                }}>Delete collection</button>
      </div>
    </div>
  );
}

function NewCollection({ siteId, onClose, onCreated }: {
  siteId: string; onClose: () => void; onCreated: (c: CollectionInfo) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [preset, setPreset] = useState('blog');
  const [name, setName] = useState('');
  const [path, setPath] = useState('');
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  const create = async () => {
    setError(null);
    try {
      onCreated(await api.createCollection(siteId, preset, name || undefined, path || undefined));
    } catch (e) {
      setError(describe(e));
    }
  };
  return (
    <dialog ref={dialog} class="modal" onClose={onClose} aria-label="New collection">
      <div class="modal__head"><h2>New collection</h2>
        <button type="button" class="icon-btn" aria-label="Close" onClick={() => dialog.current?.close()}>✕</button></div>
      <div class="modal__body form">
        {error && <Notice tone="error">{error}</Notice>}
        <div class="preset-list" role="radiogroup" aria-label="Kind">
          {PRESETS.map(([key, label, text]) => (
            <label key={key} class={`preset${preset === key ? ' is-selected' : ''}`}>
              <input type="radio" name="preset" checked={preset === key} onChange={() => setPreset(key)} />
              <span><strong>{label}</strong><small class="muted">{text}</small></span>
            </label>
          ))}
        </div>
        <div class="form-grid">
          <label class="field"><span>Name (optional)</span><input value={name} placeholder={PRESETS.find((p) => p[0] === preset)?.[1]}
                 onInput={(e) => setName(e.currentTarget.value)} /></label>
          <label class="field"><span>Address (optional)</span><input value={path} placeholder={`/${preset === 'custom' ? 'collection' : preset}`}
                 spellcheck={false} onInput={(e) => setPath(e.currentTarget.value)} /></label>
        </div>
        <p class="hint">Makes a page at that address listing the items, and a page that lays out each item. Both use your site's menu and footer.</p>
      </div>
      <div class="modal__foot">
        <button type="button" class="btn" onClick={() => dialog.current?.close()}>Cancel</button>
        <button type="button" class="btn btn--primary" onClick={() => void create()}>Create</button>
      </div>
    </dialog>
  );
}
