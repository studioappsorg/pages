/**
 * Settings: the site's name and description, its menu, its theme (owners) with a live preview,
 * and the owner's own site values, usable as {{globals.<key>}} in any text.
 */

import { useEffect, useRef, useState } from 'preact/hooks';
import { api, type DnsCheck, type DomainInfo, type Integration, type StudioApp, type Analytics, type CustomField, type Globals, type NavItem, type PageSummary, type Publishing, type Theme } from '../api';
import { MediaPicker } from '../media/Picker';
import { oneOf, usePref } from '../prefs';
import { useSession } from '../session';
import { useCurrentSite } from '../site';
import { describe, humanise, Notice } from '../ui';

type Tab = 'site' | 'menu' | 'theme' | 'values' | 'apps';
const isTab = oneOf<Tab>('site', 'menu', 'theme', 'values', 'apps');

export function Settings() {
  const { siteId, error } = useCurrentSite();
  const { user } = useSession();
  const owner = user.role === 'owner';
  const [tab, setTab] = usePref<Tab>('settings-tab', 'site', isTab);
  const [globals, setGlobals] = useState<Globals | null>(null);
  const [schema, setSchema] = useState<CustomField[]>([]);
  const [pages, setPages] = useState<PageSummary[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    if (!siteId) return;
    api.globals(siteId).then((g) => { setGlobals(g.globals); setSchema(g.schema); }, (e) => setLoadError(describe(e)));
    api.pages(siteId).then(setPages, () => setPages([]));
  }, [siteId]);

  const tabs: [Tab, string][] = [['site', 'Site'], ['menu', 'Menu'], ['theme', 'Theme'], ['values', 'Site values'], ['apps', 'Studio Apps']];
  return (
    <main class="content content--wide">
      <div class="page-header">
        <div>
          <h1>Settings</h1>
          <p class="muted">{globals?.siteName ?? ''}</p>
        </div>
      </div>
      <div class="tabs tabs--page" role="tablist">
        {tabs.map(([key, label]) => (
          <button key={key} type="button" role="tab" aria-selected={tab === key} onClick={() => setTab(key)}>{label}</button>
        ))}
      </div>
      {(error || loadError) && <Notice tone="error">{error ?? loadError}</Notice>}
      {siteId && globals && tab === 'site' && (
        <div class="settings-stack">
          <SiteTab siteId={siteId} globals={globals} onSaved={setGlobals} />
          {owner && <PublishingCard siteId={siteId} />}
          {owner && <DomainCard siteId={siteId} />}
        </div>
      )}
      {siteId && globals && tab === 'menu' && <MenuTab siteId={siteId} globals={globals} pages={pages} onSaved={setGlobals} />}
      {siteId && tab === 'theme' && (owner ? <ThemeTab siteId={siteId} pages={pages} /> : <OwnersOnly />)}
      {siteId && globals && tab === 'values' && (
        <ValuesTab siteId={siteId} globals={globals} schema={schema} owner={owner}
                   onSaved={(g, s) => { setGlobals(g); setSchema(s); }} />
      )}
      {siteId && tab === 'apps' && (owner ? <AppsTab siteId={siteId} /> : <OwnersOnly />)}
    </main>
  );
}

function OwnersOnly() {
  return <div class="card"><p>Only the site's owners can change this.</p></div>;
}

/** Save button state shared by the tabs. */
function useSave(): { busy: boolean; done: boolean; error: string | null; run: (action: () => Promise<void>) => Promise<void> } {
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
      setDone(true);
      setTimeout(() => setDone(false), 1800);
    } catch (e) {
      setError(describe(e));
    } finally {
      setBusy(false);
    }
  };
  return { busy, done, error, run };
}

function SaveBar({ busy, done, dirty, onSave }: { busy: boolean; done: boolean; dirty: boolean; onSave: () => void }) {
  return (
    <div class="save-bar">
      <button type="button" class="btn btn--primary" disabled={busy || !dirty} onClick={onSave}>
        {busy ? 'Saving…' : 'Save changes'}
      </button>
      <span class="muted small" role="status">{done ? 'Saved.' : dirty ? 'Unsaved changes' : ''}</span>
    </div>
  );
}

// --------------------------------------------------------------------------- site

function SiteTab({ siteId, globals, onSaved }: { siteId: string; globals: Globals; onSaved: (g: Globals) => void }) {
  const [name, setName] = useState(globals.siteName);
  const [description, setDescription] = useState(globals.description ?? '');
  const save = useSave();
  const dirty = name !== globals.siteName || description !== (globals.description ?? '');
  return (
    <div class="card form-card settings-card">
      {save.error && <Notice tone="error">{save.error}</Notice>}
      <label class="field">
        <span>Site name</span>
        <input value={name} maxLength={120} onInput={(e) => setName(e.currentTarget.value)} />
      </label>
      <div class="field">
        <label for="site-description">Description</label>
        <textarea id="site-description" rows={3} maxLength={300} value={description} aria-describedby="site-description-hint"
                  onInput={(e) => setDescription(e.currentTarget.value)} />
        <small class="hint" id="site-description-hint">Shown by search engines for pages without their own description.</small>
      </div>
      <SaveBar {...save} dirty={dirty}
               onSave={() => void save.run(async () => onSaved((await api.saveGlobals(siteId, { ...globals, siteName: name, description })).globals))} />
    </div>
  );
}

// --------------------------------------------------------------------------- menu

function MenuTab({ siteId, globals, pages, onSaved }: {
  siteId: string; globals: Globals; pages: PageSummary[]; onSaved: (g: Globals) => void;
}) {
  const [items, setItems] = useState<NavItem[]>(globals.nav ?? []);
  const save = useSave();
  const dirty = JSON.stringify(items) !== JSON.stringify(globals.nav ?? []);
  const set = (i: number, item: NavItem) => setItems(items.map((x, j) => (j === i ? item : x)));
  const move = (i: number, to: number) => {
    if (to < 0 || to >= items.length) return;
    const next = [...items];
    const [item] = next.splice(i, 1);
    next.splice(to, 0, item!);
    setItems(next);
  };
  return (
    <div class="card form-card settings-card">
      <p class="muted">The links in the navigation bar, in order. A page link follows the page if its address changes.</p>
      {save.error && <Notice tone="error">{save.error}</Notice>}
      <ol class="menu-list">
        {items.map((item, i) => (
          <li key={i} class="menu-item">
            <label class="field">
              <span>Label</span>
              <input value={item.label} maxLength={60} onInput={(e) => set(i, { ...item, label: e.currentTarget.value })} />
            </label>
            <label class="field">
              <span>Goes to</span>
              <select value={item.page ? `page:${item.page}` : 'link'}
                      onChange={(e) => {
                        const v = e.currentTarget.value;
                        set(i, v === 'link' ? { label: item.label, link: item.link ?? '', style: item.style }
                                            : { label: item.label, page: v.slice(5), style: item.style });
                      }}>
                {pages.map((p) => <option key={p.id} value={`page:${p.id}`}>{p.title} ({p.slug})</option>)}
                <option value="link">Another address…</option>
              </select>
            </label>
            {!item.page && (
              <label class="field">
                <span>Address</span>
                <input value={item.link ?? ''} placeholder="https://… or #section"
                       onInput={(e) => set(i, { ...item, link: e.currentTarget.value })} />
              </label>
            )}
            <div class="menu-item__tools">
              <label class="check">
                <input type="checkbox" checked={item.style === 'button'}
                       onChange={(e) => set(i, { ...item, style: e.currentTarget.checked ? 'button' : undefined })} />
                <span>Show as a button</span>
              </label>
              <span>
                <button type="button" class="icon-btn" aria-label="Move up" disabled={i === 0} onClick={() => move(i, i - 1)}>↑</button>
                <button type="button" class="icon-btn" aria-label="Move down" disabled={i === items.length - 1} onClick={() => move(i, i + 1)}>↓</button>
                <button type="button" class="icon-btn icon-btn--danger" aria-label={`Remove ${item.label}`}
                        onClick={() => setItems(items.filter((_, j) => j !== i))}>✕</button>
              </span>
            </div>
          </li>
        ))}
      </ol>
      <button type="button" class="btn btn--small" disabled={items.length >= 20}
              onClick={() => setItems([...items, { label: 'New link', page: pages[0]?.id }])}>Add a link</button>
      <SaveBar {...save} dirty={dirty}
               onSave={() => void save.run(async () => onSaved((await api.saveGlobals(siteId, { ...globals, nav: items })).globals))} />
    </div>
  );
}

// --------------------------------------------------------------------------- theme

const COLOR_ROLES: [string, string][] = [['bg', 'Background'], ['text', 'Text'], ['accent', 'Accent'], ['muted', 'Quiet text']];
const RADII = ['0px', '6px', '10px', '14px', '20px'];
const WIDTHS = ['960px', '1120px', '1160px', '1280px'];

function ThemeTab({ siteId, pages }: { siteId: string; pages: PageSummary[] }) {
  const [saved, setSaved] = useState<Theme | null>(null);
  const [theme, setTheme] = useState<Theme | null>(null);
  const [fonts, setFonts] = useState<string[]>([]);
  const [mode, setMode] = useState<'light' | 'dark'>('light');
  const save = useSave();
  useEffect(() => {
    api.theme(siteId).then((t) => { setSaved(t.theme); setTheme(t.theme); setFonts(t.fonts); }, () => undefined);
  }, [siteId]);
  if (!theme || !saved) return null;
  const dirty = JSON.stringify(theme) !== JSON.stringify(saved);
  const setColor = (role: string, value: string) =>
    setTheme({ ...theme, colors: { ...theme.colors, [mode]: { ...theme.colors[mode], [role]: value } } });
  const home = pages.find((p) => p.slug === '/') ?? pages[0];

  return (
    <div class="theme-editor">
      <div class="card form-card">
        {save.error && <Notice tone="error">{save.error}</Notice>}
        <div class="field">
          <span id="theme-mode">Colours for</span>
          <div class="segmented segmented--field" role="group" aria-labelledby="theme-mode">
            <button type="button" aria-pressed={mode === 'light'} onClick={() => setMode('light')}>Light mode</button>
            <button type="button" aria-pressed={mode === 'dark'} onClick={() => setMode('dark')}>Dark mode</button>
          </div>
        </div>
        <div class="color-grid">
          {COLOR_ROLES.map(([role, label]) => (
            <label key={role} class="color-field">
              <input type="color" value={theme.colors[mode][role] ?? '#000000'} onInput={(e) => setColor(role, e.currentTarget.value)} />
              <span><strong>{label}</strong><code>{theme.colors[mode][role]}</code></span>
            </label>
          ))}
        </div>
        <div class="form-grid">
          {(['heading', 'body'] as const).map((role) => (
            <label key={role} class="field">
              <span>{role === 'heading' ? 'Headings font' : 'Text font'}</span>
              <select value={theme.fonts[role]} onChange={(e) => setTheme({ ...theme, fonts: { ...theme.fonts, [role]: e.currentTarget.value } })}>
                {[...new Set([theme.fonts[role], ...(theme.fontFiles ?? []).map((f) => f.family), ...fonts])].map((f) => (
                  <option key={f} value={f}>{f}{theme.fontFiles?.some((x) => x.family === f) ? ' (included)' : ''}</option>
                ))}
              </select>
            </label>
          ))}
          <label class="field">
            <span>Corners</span>
            <select value={theme.radius} onChange={(e) => setTheme({ ...theme, radius: e.currentTarget.value })}>
              {[...new Set([theme.radius, ...RADII])].map((r) => <option key={r} value={r}>{r === '0px' ? 'Square' : r}</option>)}
            </select>
          </label>
          <label class="field">
            <span>Page width</span>
            <select value={theme.maxWidth} onChange={(e) => setTheme({ ...theme, maxWidth: e.currentTarget.value })}>
              {[...new Set([theme.maxWidth, ...WIDTHS])].map((w) => <option key={w} value={w}>{w}</option>)}
            </select>
          </label>
        </div>
        <div class="field">
          <span id="theme-spacing">Spacing</span>
          <div class="segmented segmented--field" role="group" aria-labelledby="theme-spacing">
            {(['compact', 'comfortable', 'airy'] as const).map((s) => (
              <button key={s} type="button" aria-pressed={theme.spacing === s} onClick={() => setTheme({ ...theme, spacing: s })}>{humanise(s)}</button>
            ))}
          </div>
        </div>
        <p class="hint">Fonts marked "included" come with the template and work for every visitor. Others are used when the visitor's computer has them.</p>
        <div class="save-bar">
          <button type="button" class="btn btn--primary" disabled={save.busy || !dirty}
                  onClick={() => void save.run(async () => { const t = await api.saveTheme(siteId, theme); setSaved(t.theme); setTheme(t.theme); })}>
            {save.busy ? 'Saving…' : 'Save theme'}
          </button>
          <button type="button" class="btn" disabled={!dirty} onClick={() => setTheme(saved)}>Undo changes</button>
          <span class="muted small" role="status">{save.done ? 'Saved.' : ''}</span>
        </div>
      </div>
      {home && <ThemePreview siteId={siteId} pageId={home.id} theme={theme} mode={mode} />}
    </div>
  );
}

function ThemePreview({ siteId, pageId, theme, mode }: { siteId: string; pageId: string; theme: Theme; mode: 'light' | 'dark' }) {
  const frame = useRef<HTMLIFrameElement>(null);
  const scroll = useRef(0);
  useEffect(() => {
    const timer = setTimeout(() => {
      api.previewHtml(siteId, pageId, null, theme).then((html) => {
        if (!frame.current) return;
        scroll.current = frame.current.contentWindow?.scrollY ?? 0;
        frame.current.srcdoc = html;
      }, () => undefined);
    }, 150);
    return () => clearTimeout(timer);
  }, [siteId, pageId, theme]);
  const apply = () => {
    const doc = frame.current?.contentDocument;
    if (doc?.documentElement) doc.documentElement.dataset.theme = mode;
  };
  useEffect(apply, [mode]);
  return (
    <div class="theme-preview">
      <iframe ref={frame} class="preview-frame" title="Theme preview" sandbox="allow-same-origin"
              onLoad={() => { apply(); frame.current?.contentWindow?.scrollTo(0, scroll.current); }} />
    </div>
  );
}

// --------------------------------------------------------------------------- site values

const TYPES: [CustomField['type'], string][] = [
  ['text', 'Text'], ['markdown', 'Formatted text'], ['link', 'Link'], ['image', 'Image address'], ['number', 'Number'], ['toggle', 'Yes / no'],
];

function ValuesTab({ siteId, globals, schema, owner, onSaved }: {
  siteId: string; globals: Globals; schema: CustomField[]; owner: boolean; onSaved: (g: Globals, s: CustomField[]) => void;
}) {
  const [fields, setFields] = useState<CustomField[]>(schema);
  const [values, setValues] = useState<Globals>(globals);
  const save = useSave();
  const schemaDirty = JSON.stringify(fields) !== JSON.stringify(schema);
  const valuesDirty = JSON.stringify(values) !== JSON.stringify(globals);

  const setField = (i: number, f: CustomField) => setFields(fields.map((x, j) => (j === i ? f : x)));
  const keyFrom = (label: string) =>
    label.trim().toLowerCase().replace(/[^a-z0-9]+(.)?/g, (_, c: string | undefined) => (c ? c.toUpperCase() : '')).replace(/^[^a-z]+/, '') || 'value';

  return (
    <div class="values-tab">
      <div class="card form-card settings-card">
        <h2>Values</h2>
        <p class="muted">
          Use these anywhere in your text by writing <code>{'{{globals.key}}'}</code>, for example <code>{'{{globals.phone}}'}</code>.
          Change one here and every page that uses it follows.
        </p>
        {save.error && <Notice tone="error">{save.error}</Notice>}
        {schema.length === 0 && <p class="muted small">No values yet.{owner ? ' Add some below.' : ''}</p>}
        {schema.map((f) => (
          <label key={f.key} class={f.type === 'toggle' ? 'check' : 'field'}>
            {f.type === 'toggle' ? (
              <>
                <input type="checkbox" checked={Boolean(values[f.key])} onChange={(e) => setValues({ ...values, [f.key]: e.currentTarget.checked })} />
                <span>{f.label} <code class="muted">{`{{globals.${f.key}}}`}</code></span>
              </>
            ) : (
              <>
                <span>{f.label} <code class="muted">{`{{globals.${f.key}}}`}</code></span>
                {f.type === 'markdown' || f.multiline ? (
                  <textarea rows={3} value={String(values[f.key] ?? '')} onInput={(e) => setValues({ ...values, [f.key]: e.currentTarget.value })} />
                ) : (
                  <input type={(f.type === 'number' ? 'number' : 'text') as 'text'} value={String(values[f.key] ?? '')}
                         onInput={(e) => setValues({ ...values, [f.key]: e.currentTarget.value })} />
                )}
              </>
            )}
          </label>
        ))}
        {schema.length > 0 && (
          <SaveBar {...save} dirty={valuesDirty}
                   onSave={() => void save.run(async () => { const r = await api.saveGlobals(siteId, values); onSaved(r.globals, r.schema); setValues(r.globals); })} />
        )}
      </div>
      {owner && (
        <div class="card form-card settings-card">
          <h2>Which values</h2>
          <p class="muted">Add the details you repeat across pages: a phone number, an app's address, a price.</p>
          {fields.map((f, i) => (
            <div key={i} class="schema-row">
              <label class="field">
                <span>Label</span>
                <input value={f.label} onInput={(e) => {
                  const label = e.currentTarget.value;
                  const isNew = !schema.some((s) => s.key === f.key);
                  setField(i, { ...f, label, key: isNew ? keyFrom(label) : f.key });
                }} />
              </label>
              <label class="field">
                <span>Key</span>
                <input value={f.key} spellcheck={false} onInput={(e) => setField(i, { ...f, key: e.currentTarget.value })} />
              </label>
              <label class="field">
                <span>Type</span>
                <select value={f.type} onChange={(e) => setField(i, { ...f, type: e.currentTarget.value as CustomField['type'] })}>
                  {TYPES.map(([t, l]) => <option key={t} value={t}>{l}</option>)}
                </select>
              </label>
              <button type="button" class="icon-btn icon-btn--danger" aria-label={`Remove ${f.label}`}
                      onClick={() => setFields(fields.filter((_, j) => j !== i))}>✕</button>
            </div>
          ))}
          <button type="button" class="btn btn--small" onClick={() => setFields([...fields, { key: 'value', type: 'text', label: '' }])}>
            Add a value
          </button>
          <SaveBar {...save} dirty={schemaDirty}
                   onSave={() => void save.run(async () => { const r = await api.saveSchema(siteId, fields); onSaved(r.globals, r.schema); setFields(r.schema); })} />
        </div>
      )}
    </div>
  );
}

// --------------------------------------------------------------------------- publishing

function PublishingCard({ siteId }: { siteId: string }) {
  const [saved, setSaved] = useState<Publishing | null>(null);
  const [value, setValue] = useState<Publishing | null>(null);
  const [picking, setPicking] = useState(false);
  const save = useSave();
  useEffect(() => {
    api.publishing(siteId).then((p) => { setSaved(p); setValue(p); }, () => undefined);
  }, [siteId]);
  if (!value || !saved) return null;
  const a = value.analytics;
  const setA = (changes: Partial<Analytics>) => setValue({ ...value, analytics: { ...a, ...changes } });
  return (
    <div class="card form-card settings-card">
      <h2>Publishing</h2>
      {save.error && <Notice tone="error">{save.error}</Notice>}
      <div class="field">
        <label for="site-url">Site address</label>
        <input id="site-url" value={value.url} placeholder="https://example.com" spellcheck={false} aria-describedby="site-url-hint"
               onInput={(e) => setValue({ ...value, url: e.currentTarget.value })} />
        <small class="hint" id="site-url-hint">Used for the sitemap, feeds and links shared on social media.</small>
      </div>
      <div class="field">
        <span>Share image</span>
        <div class="file-input">
          {value.shareImage ? <img class="share-thumb" src={api.mediaUrl(siteId, value.shareImage)} alt="" /> : <span class="muted small">None</span>}
          <button type="button" class="btn btn--small" onClick={() => setPicking(true)}>Choose…</button>
          {value.shareImage && <button type="button" class="btn btn--small" onClick={() => setValue({ ...value, shareImage: '' })}>Remove</button>}
        </div>
        <small class="hint">Shown when a page is shared and has no image of its own. 1200 × 630 works best.</small>
      </div>
      {picking && <MediaPicker siteId={siteId} current={value.shareImage} onClose={() => setPicking(false)}
                               onPick={(m) => setValue({ ...value, shareImage: m.path })} />}
      <label class="field">
        <span>Visitor statistics</span>
        <select value={a.provider} onChange={(e) => setValue({ ...value, analytics: { provider: e.currentTarget.value as Analytics['provider'] } })}>
          <option value="none">None</option>
          <option value="goatcounter">GoatCounter</option>
          <option value="plausible">Plausible</option>
          <option value="umami">Umami</option>
        </select>
      </label>
      {a.provider === 'goatcounter' && (
        <label class="field"><span>GoatCounter address</span>
          <input value={a.endpoint ?? ''} placeholder="https://stats.example.com" onInput={(e) => setA({ endpoint: e.currentTarget.value })} /></label>
      )}
      {a.provider === 'plausible' && (
        <div class="form-grid">
          <label class="field"><span>Domain</span><input value={a.domain ?? ''} placeholder="example.com" onInput={(e) => setA({ domain: e.currentTarget.value })} /></label>
          <label class="field"><span>Script address</span><input value={a.script ?? ''} placeholder="https://plausible.io/js/script.js" onInput={(e) => setA({ script: e.currentTarget.value })} /></label>
        </div>
      )}
      {a.provider === 'umami' && (
        <div class="form-grid">
          <label class="field"><span>Script address</span><input value={a.script ?? ''} placeholder="https://umami.example.com/script.js" onInput={(e) => setA({ script: e.currentTarget.value })} /></label>
          <label class="field"><span>Website id</span><input value={a.website ?? ''} onInput={(e) => setA({ website: e.currentTarget.value })} /></label>
        </div>
      )}
      {a.provider !== 'none' && <p class="hint">Added to published pages only, never to the editor's preview.</p>}
      <SaveBar {...save} dirty={JSON.stringify(value) !== JSON.stringify(saved)}
               onSave={() => void save.run(async () => { const p = await api.savePublishing(siteId, value); setSaved(p); setValue(p); })} />
    </div>
  );
}

// --------------------------------------------------------------------------- Studio Apps

const APP_TEXT: Record<StudioApp, { what: string; placeholder: string }> = {
  formstudio: {
    what: 'Adds the Form section: any published FormStudio form, shown on your page and kept up to date as you change it in FormStudio.',
    placeholder: 'https://forms.example.com',
  },
  mailstudio: {
    what: 'Adds the Newsletter signup section: a signup form in your site\'s own style that adds people to a MailStudio list.',
    placeholder: 'https://mail.example.com',
  },
};

function AppsTab({ siteId }: { siteId: string }) {
  const [apps, setApps] = useState<Record<StudioApp, Integration> | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.integrations(siteId).then(setApps, (e) => setError(describe(e)));
  }, [siteId]);
  if (error) return <Notice tone="error">{error}</Notice>;
  if (!apps) return null;
  return (
    <div class="settings-stack">
      {(Object.keys(APP_TEXT) as StudioApp[]).map((app) => (
        <AppCard key={app} siteId={siteId} app={app} saved={apps[app]}
                 onSaved={(next) => setApps({ ...apps, [app]: next })} />
      ))}
      <p class="muted small settings-note">
        API keys stay in PublishStudio: they're never shown again, never exported with a template and never put in
        published pages. A key with read access is enough.
      </p>
    </div>
  );
}

function AppCard({ siteId, app, saved, onSaved }: {
  siteId: string; app: StudioApp; saved: Integration; onSaved: (next: Integration) => void;
}) {
  const [url, setUrl] = useState(saved.url);
  const [key, setKey] = useState('');
  const save = useSave();
  const dirty = url.trim().replace(/\/+$/, '') !== saved.url || key.trim() !== '';
  const check = saved.check;
  const idBase = `app-${app}`;
  return (
    <div class="card form-card settings-card">
      <h2>{saved.name}</h2>
      <p class="muted">{APP_TEXT[app].what}</p>
      {save.error && <Notice tone="error">{save.error}</Notice>}
      <div class="field">
        <label for={`${idBase}-url`}>Address</label>
        <input id={`${idBase}-url`} value={url} placeholder={APP_TEXT[app].placeholder} spellcheck={false}
               autocomplete="off" onInput={(e) => setUrl(e.currentTarget.value)} />
      </div>
      <div class="field">
        <label for={`${idBase}-key`}>API key</label>
        <input id={`${idBase}-key`} type="password" value={key} autocomplete="off" spellcheck={false}
               placeholder={saved.hasKey ? 'Saved (type a new one to replace it)' : `Made in ${saved.name}`}
               aria-describedby={`${idBase}-key-hint`} onInput={(e) => setKey(e.currentTarget.value)} />
        <small class="hint" id={`${idBase}-key-hint`}>In {saved.name}, make an API key for this site. Read access is enough.</small>
      </div>
      {check && (
        <p class={`app-status ${check.ok ? 'app-status--ok' : 'app-status--bad'}`} role="status">
          <span aria-hidden="true">{check.ok ? '●' : '▲'}</span> {check.message}
        </p>
      )}
      <div class="save-bar">
        <button type="button" class="btn btn--primary" disabled={save.busy || !dirty || !url.trim()}
                onClick={() => void save.run(async () => {
                  const next = await api.saveIntegration(siteId, app, { url, key: key.trim() ? key.trim() : null });
                  setKey('');
                  setUrl(next.url);
                  onSaved(next);
                })}>
          {save.busy ? 'Checking…' : 'Save and check'}
        </button>
        {saved.connected && !dirty && (
          <button type="button" class="btn" disabled={save.busy}
                  onClick={() => void save.run(async () => onSaved(await api.checkIntegration(siteId, app)))}>
            Check again
          </button>
        )}
        {saved.url && (
          <button type="button" class="btn btn--danger" disabled={save.busy}
                  onClick={() => void save.run(async () => {
                    const next = await api.saveIntegration(siteId, app, { url: '' });
                    setUrl('');
                    setKey('');
                    onSaved(next);
                  })}>
            Disconnect
          </button>
        )}
      </div>
    </div>
  );
}

// --------------------------------------------------------------------------- domain

const DOMAIN_STATE: Record<DomainInfo['state'], string> = {
  none: '',
  local: 'Not on this computer',
  pending: 'Being set up',
  live: 'Live',
  failed: 'Not live',
};

function DomainCard({ siteId }: { siteId: string }) {
  const [info, setInfo] = useState<DomainInfo | null>(null);
  const [domain, setDomain] = useState('');
  const [redirectOther, setRedirectOther] = useState(true);
  const [dns, setDns] = useState<DnsCheck | null>(null);
  const save = useSave();
  const load = (next: DomainInfo) => { setInfo(next); setDomain(next.domain); setRedirectOther(next.redirectOther || !next.domain); };
  useEffect(() => { api.domain(siteId).then(load, () => undefined); }, [siteId]);
  // While the server picks a change up, look again every few seconds.
  useEffect(() => {
    if (info?.state !== 'pending') return;
    const timer = setTimeout(() => { api.domain(siteId).then(setInfo, () => undefined); }, 3000);
    return () => clearTimeout(timer);
  }, [info, siteId]);
  if (!info) return null;
  const typed = domain.trim().toLowerCase();
  const withWww = typed.startsWith('www.') ? typed.slice(4) : `www.${typed || 'example.com'}`;
  const dirty = typed !== info.domain || (Boolean(info.domain) && redirectOther !== info.redirectOther);
  return (
    <div class="card form-card settings-card">
      <h2>Domain</h2>
      <p class="muted">The address visitors use for this site. Point the domain at this server, then save.</p>
      {save.error && <Notice tone="error">{save.error}</Notice>}
      <div class="field">
        <label for="site-domain">Domain</label>
        <input id="site-domain" value={domain} placeholder="example.com" spellcheck={false} autocomplete="off"
               aria-describedby="site-domain-hint" onInput={(e) => setDomain(e.currentTarget.value)} />
        <small class="hint" id="site-domain-hint">
          {info.serverIps.length
            ? <>At your domain's DNS provider, add an <strong>A record</strong> for it with the value <code>{info.serverIps.join(' or ')}</code>.</>
            : 'At your domain\'s DNS provider, add an A record pointing to this server\'s IP address.'}
        </small>
      </div>
      <label class="check">
        <input type="checkbox" checked={redirectOther} onChange={(e) => setRedirectOther(e.currentTarget.checked)} />
        <span>Send {withWww} here too</span>
      </label>
      {info.domain && info.state !== 'none' && (
        <p class={`app-status app-status--${info.state === 'live' ? 'ok' : info.state === 'failed' ? 'bad' : 'wait'}`} role="status">
          <span aria-hidden="true">{info.state === 'live' ? '●' : info.state === 'failed' ? '▲' : '○'}</span>
          <strong>{DOMAIN_STATE[info.state]}.</strong> {info.message}
          {info.state === 'live' && <> <a href={`https://${info.domain}/`} target="_blank" rel="noopener">Open https://{info.domain} ↗</a></>}
        </p>
      )}
      {dns && (
        <ul class="dns-check">
          {dns.names.map((n) => (
            <li key={n.name} class={n.ok ? 'is-ok' : 'is-bad'}>
              <strong>{n.name}</strong> {n.addresses.length ? <code>{n.addresses.join(', ')}</code> : null}
              <span>{n.advice}</span>
            </li>
          ))}
        </ul>
      )}
      <div class="save-bar">
        <button type="button" class="btn btn--primary" disabled={save.busy || !dirty || !typed}
                onClick={() => void save.run(async () => { load(await api.saveDomain(siteId, typed, redirectOther)); setDns(null); })}>
          {save.busy ? 'Saving…' : 'Save domain'}
        </button>
        {info.domain && (
          <button type="button" class="btn" disabled={save.busy}
                  onClick={() => void save.run(async () => setDns(await api.checkDomain(siteId)))}>
            Check DNS
          </button>
        )}
        {info.domain && (
          <button type="button" class="btn btn--danger" disabled={save.busy}
                  onClick={() => void save.run(async () => { load(await api.removeDomain(siteId)); setDns(null); })}>
            Remove
          </button>
        )}
      </div>
    </div>
  );
}
