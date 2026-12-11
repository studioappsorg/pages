/**
 * Collections: blog posts, guides, release notes and your own kinds of item.
 *
 *   ┌ collections ┐┌ items ──────────────┐┌ item editor ─────────┐┌ preview ┐
 *
 * An item's fields save themselves a moment after you stop typing; the preview follows as you type.
 * Publishing, the date and the address save as soon as they change.
 */

import { Modal, openDrawer, Workspace, type PanelContent } from '@studioapps/ui';
import { useEffect, useMemo, useRef, useState } from 'preact/hooks';
import { api, type CollectionInfo, type Field, type Item, type PageSummary, type Values } from '../api';
import { History, HoldBack } from '../editor/History';
import { SectionFields } from '../editor/Fields';
import { navigate, onLeave } from '../router';
import { useSession } from '../session';
import { can, useCurrentSite } from '../site';
import { BASE } from '../studio';
import { describe, humanise, Notice } from '../ui';
import { oneOf, usePref } from '../prefs';
import { helpFor } from '../sides';
import { GridPages } from '../parts';

const isView = oneOf<'write' | 'preview'>('write', 'preview');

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
    if (!collectionId && collections?.length) navigate(`/posts/${collections[0]!.id}`, { replace: true });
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
      navigate(`/posts/${collection.id}/${created.id}`);
    } catch (e) {
      setError(describe(e));
    }
  };

  // At first glance (0.30): the posts on the left, the one being written in the middle, how to on
  // the right. Which collection, its settings and a new one are choices at the top of the list.
  const left: PanelContent = {
    title: collection ? collection.name : 'Posts',
    count: items?.length,
    body: (
      <div class="posts-side">
        {collections && collections.length > 0 && (collections.length > 1 || owner) && (
          <div class="posts-side__which">
            <select value={collectionId ?? ''} aria-label="Collection" onChange={(e) => navigate(`/posts/${e.currentTarget.value}`)}>
              {collections.map((c) => <option key={c.id} value={c.id}>{c.name} · {c.published ?? 0}/{c.items ?? 0} published</option>)}
            </select>
            {owner && (
              <button type="button" class="icon-btn" aria-label="Collection settings" title="Collection settings: its fields, address and feed"
                      disabled={!collection} onClick={() => setSettings(true)}>⚙</button>
            )}
          </div>
        )}
        {collections && !collections.length && <p class="muted small">No collections yet.</p>}
        {collection && (
          <>
            <button type="button" class="btn btn--primary btn--block" onClick={() => { openDrawer(null); void newItem(); }}>New {noun.one}</button>
            <input class="search search--block" type="search" placeholder="Search" aria-label={`Search ${collection.name}`}
                   value={query} onInput={(e) => setQuery(e.currentTarget.value)} />
            <GridPages items={shown} class="item-list" reset={`${collectionId}:${query}`}>
              {(page) => page.map((i) => (
                    <li key={i.id}>
                      <button type="button" class={`item-row${i.id === itemId ? ' is-active' : ''}`}
                              onClick={() => { openDrawer(null); navigate(`/posts/${collection.id}/${i.id}`); }}>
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
            </GridPages>
            {items && !items.length && <p class="muted small">Nothing here yet. Press New {noun.one} to write the first one.</p>}
          </>
        )}
        {owner && <button type="button" class="link-btn small" onClick={() => setCreating(true)}>+ New collection</button>}
      </div>
    ),
  };

  return (
    <Workspace left={left} right={helpFor('/posts')}>
      <main class="content posts-main">
        {error && <Notice tone="error">{error}</Notice>}
        {siteId && collection && item ? (
          <ItemEditor key={`${item.id}:${restores}`} siteId={siteId} collection={collection} item={item} pages={pages} noun={noun}
                      onRestored={() => {
                        if (siteId && collectionId) void api.items(siteId, collectionId).then((list) => { setItems(list); setRestores((n) => n + 1); });
                      }}
                      onChange={(changed) => {
                        if (changed.status !== item.status) void reloadCollections();
                        setItems((list) => (list ?? []).map((i) => (i.id === changed.id ? changed : i)));
                      }}
                      onDeleted={() => { setItems((items ?? []).filter((i) => i.id !== item.id)); navigate(`/posts/${collection.id}`); void reloadCollections(); }} />
        ) : (
          <div class="empty posts-empty">
            {collection ? (
              <>
                <h2>{items?.length ? `Choose a ${noun.one}` : `No ${noun.many} yet`}</h2>
                <p>{items?.length ? `Click one on the left to work on it, or start a new one.` : `Write the first one: it's a draft until you publish it.`}</p>
                <button type="button" class="btn btn--primary" onClick={() => void newItem()}>New {noun.one}</button>
              </>
            ) : collections && !collections.length ? (
              <>
                <h2>No collections yet</h2>
                <p>A collection is a set of things you publish often: blog posts, guides, downloads.</p>
                {owner && <button type="button" class="btn btn--primary" onClick={() => setCreating(true)}>New collection</button>}
              </>
            ) : null}
          </div>
        )}
      </main>

      {settings && siteId && collection && (
        <Modal title={`${collection.name}: settings`} onClose={() => setSettings(false)}
               intro="What each item holds, its address and its feed.">
          <div class="ui-modal__body part-modal">
            <CollectionSettings siteId={siteId} collection={collection} pages={pages}
                                onSaved={(c) => setCollections((collections ?? []).map((x) => (x.id === c.id ? { ...x, ...c } : x)))}
                                onDeleted={() => { setSettings(false); navigate('/posts'); void reloadCollections(); }} />
          </div>
        </Modal>
      )}
      {creating && siteId && (
        <NewCollection siteId={siteId} onClose={() => setCreating(false)}
                       onCreated={(c) => { setCreating(false); void reloadCollections(); navigate(`/posts/${c.id}`); }} />
      )}
    </Workspace>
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
  const [view, setView] = usePref<'write' | 'preview'>('post-view', 'write', isView);
  const [settingsOpen, setSettingsOpen] = useState(false);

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
  const title = String(values.title ?? '') || 'Untitled';
  // Writing first, full width; the preview and the post's settings are one press away (0.30).
  return (
    <section class="item-editor item-editor--fit" aria-label={noun.one === 'post' ? 'Post' : 'Item'}>
      <div class="preview-bar item-editor__bar">
        <div class="preview-bar__title">
          <h1 title={title}>{title}</h1>
          {status === 'published' && (scheduled || author) && <span class={`status status--${scheduled ? 'scheduled' : 'published'}`}>{scheduled ? 'Scheduled' : 'Published'}</span>}
          <span class={`save-state save-state--${save}`} role="status">
            {{ saved: 'All changes saved', saving: 'Saving…', unsaved: 'Unsaved changes', error: "Couldn't save" }[save]}
          </span>
        </div>
        <div class="segmented" role="group" aria-label="Show">
          <button type="button" aria-pressed={view === 'write'} onClick={() => setView('write')}>Write</button>
          <button type="button" aria-pressed={view === 'preview'} onClick={() => setView('preview')}>Preview</button>
        </div>
        <div class="actions">
          {!author && (
            <label class="check check--inline item-editor__publish">
              <input type="checkbox" checked={status === 'published'}
                     onChange={(e) => {
                       const next = e.currentTarget.checked ? 'published' : 'draft';
                       setStatus(next);
                       void change({ status: next });
                     }} />
              <span>Published</span>
            </label>
          )}
          <button type="button" class="btn" onClick={() => setSettingsOpen(true)}>{noun.one === 'post' ? 'Post' : 'Item'} settings</button>
          <a class="btn" href={url} target="_blank" rel="noopener" title="Open it as visitors see it">Open ↗</a>
        </div>
      </div>
      {error && <div class="editor__notice"><Notice tone="error">{error}</Notice></div>}
      {notMine && <div class="editor__notice"><Notice tone="info">Someone else wrote this {noun.one}: you can read it, and change your own.</Notice></div>}
      <div class="item-editor__write" hidden={view !== 'write'}>
        <div class="item-editor__column">
          {author && <p class="muted small">{status === 'published' ? 'Published.' : `A draft. When it's ready, let an editor know: they publish it.`}</p>}
          <SectionFields component={component} ctx={{ siteId, base: `${BASE}/site/${siteId}`, assets: [], pages, colors: [] }}
                         section={{ id: item.id, page_id: '', component: 'item', variant: null, values }}
                         onValues={edit} onVariant={() => undefined} />
        </div>
      </div>
      <div class="preview-stage item-editor__preview" hidden={view !== 'preview'}>
        <iframe ref={frame} class="preview-frame" title="Item preview" sandbox="allow-same-origin"
                onLoad={() => frame.current?.contentWindow?.scrollTo(0, scroll.current)} />
      </div>

      {settingsOpen && (
        <Modal title={`${noun.one === 'post' ? 'Post' : 'Item'} settings`} onClose={() => setSettingsOpen(false)}>
          <div class="ui-modal__body item-settings">
            <div class="publish-box">
              {!author && (
                <label class="field">
                  <span>Date</span>
                  <input type="datetime-local" value={localInput(item.published_at)}
                         onChange={(e) => {
                           const v = e.currentTarget.value;
                           void change(v ? { published_at: new Date(v).toISOString() } : { clear_date: true });
                         }} />
                  <small class="hint">{status === 'published' ? (scheduled ? 'It shows on the site from this date.' : 'A later date schedules it.') : 'Shown with it once it\'s published. A later date schedules it.'}</small>
                </label>
              )}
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
            <History siteId={siteId} kind="items" id={item.id} reloadKey={item.updated_at}
                     beforeRestore={flush} onRestored={() => { setSettingsOpen(false); onRestored(); }} />
            <div class="actions">
              <button type="button" class="btn btn--danger" onClick={() => { setSettingsOpen(false); void remove(); }}>Delete {noun.one}</button>
            </div>
          </div>
        </Modal>
      )}
    </section>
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
