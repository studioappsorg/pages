/**
 * The page editor.
 *
 *   ┌ Pages | Sections ┐┌──────── preview ────────┐┌ side panel ┐
 *   │ outline, palette ││ desktop / tablet / phone ││ fields     │
 *   └──────────────────┘└─────────────────────────┘└────────────┘
 *
 * Typing changes the page here at once; the preview follows a moment later, and each changed
 * section is saved shortly after you stop typing. Adding, moving, copying and deleting sections
 * are saved straight away.
 */

import { useEffect, useMemo, useRef, useState } from 'preact/hooks';
import {
  api, type Asset, type Component, type PageDetail, type PageSummary, type Preset, type Section, type SiteDetail,
  type Values,
} from '../api';
import { rememberSite } from '../site';
import { SectionFields } from '../editor/Fields';
import { Outline } from '../editor/Outline';
import { PageSettings } from '../editor/PageSettings';
import { Palette } from '../editor/Palette';
import { LayoutDialog } from '../editor/Layouts';
import { Preview } from '../editor/Preview';
import { navigate, onLeave } from '../router';
import { oneOf, usePref } from '../prefs';
import { describe, humanise, Notice } from '../ui';

type Width = 'desktop' | 'tablet' | 'phone';
const WIDTHS: Record<Width, string> = { desktop: '100%', tablet: '820px', phone: '390px' };
const isWidth = oneOf<Width>('desktop', 'tablet', 'phone');
const isTab = oneOf<'sections' | 'pages'>('sections', 'pages');
const between = (lo: number, hi: number) => (v: unknown): v is number => typeof v === 'number' && v >= lo && v <= hi;
const SAVE_DELAY = 700;

type SaveState = 'saved' | 'saving' | 'unsaved' | 'error';

export function Editor({ siteId, pageId }: { siteId?: string; pageId?: string }) {
  const [sites, setSites] = useState<{ id: string; name: string }[] | null>(null);
  const [site, setSite] = useState<SiteDetail | null>(null);
  const [components, setComponents] = useState<Component[]>([]);
  const [assets, setAssets] = useState<Asset[]>([]);
  const [presets, setPresets] = useState<Preset[]>([]);
  const [collections, setCollections] = useState<{ id: string; name: string }[]>([]);
  const [pages, setPages] = useState<PageSummary[] | null>(null);
  const [page, setPage] = useState<PageDetail | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pageError, setPageError] = useState<string | null>(null);
  const [save, setSave] = useState<SaveState>('saved');
  const [reloadKey, setReloadKey] = useState(0);
  const [adding, setAdding] = useState(false);
  // Adding a section with more than one layout: which one, and where it goes.
  const [choosing, setChoosing] = useState<{ component: string; at?: number } | null>(null);
  const [newPageTitle, setNewPageTitle] = useState<string | null>(null);

  const [width, setWidth] = usePref<Width>('preview-width', 'desktop', isWidth);
  const [tab, setTab] = usePref<'sections' | 'pages'>('editor-tab', 'sections', isTab);
  // The visual editor (GrapesJS) is loaded only when a page is designed visually.
  const [designing, setDesigning] = useState(false);
  const [visualModule, setVisualModule] = useState<typeof import('../visual/VisualEditor') | null>(null);
  const visualMode = Boolean(page && !page.is_item_template && (page.visual || designing));
  useEffect(() => {
    if (visualMode && !visualModule) void import('../visual/VisualEditor').then(setVisualModule, (e: Error) => setError(e.message));
  }, [visualMode]);
  useEffect(() => setDesigning(false), [pageId]);
  const [leftWidth, setLeftWidth] = usePref<number>('editor-left-width', 300, between(220, 520));
  const [rightWidth, setRightWidth] = usePref<number>('editor-right-width', 360, between(280, 600));

  const byId = useMemo(() => new Map(components.map((c) => [c.id, c])), [components]);
  const fail = (e: unknown) => setError(describe(e));

  // ------------------------------------------------------------------ loading

  useEffect(() => {
    api.sites().then(setSites, fail);
  }, []);

  useEffect(() => {
    if (!siteId && sites?.length) navigate(`/pages/${sites[0]!.id}`, { replace: true });
  }, [siteId, sites]);

  useEffect(() => {
    if (!siteId) return;
    setSite(null);
    setPages(null);
    api.site(siteId).then(setSite, fail);
    api.pages(siteId).then(setPages, fail);
    api.assets(siteId).then(setAssets, () => setAssets([]));
    api.siteComponents(siteId).then(setComponents, fail);
    api.presets(siteId).then(setPresets, () => setPresets([]));
    api.collections(siteId).then((c) => setCollections(c.map(({ id, name }) => ({ id, name }))), () => setCollections([]));
    rememberSite(siteId);
  }, [siteId]);

  useEffect(() => {
    if (siteId && !pageId && pages?.length) {
      const home = pages.find((p) => p.slug === '/') ?? pages[0]!;
      navigate(`/pages/${siteId}/${home.id}`, { replace: true });
    }
  }, [siteId, pageId, pages]);

  useEffect(() => {
    if (!siteId || !pageId) return;
    setPage(null);
    setSelected(null);
    setPageError(null);
    api.page(siteId, pageId).then(setPage, fail);
  }, [siteId, pageId]);

  const refreshPages = () => siteId && api.pages(siteId).then(setPages, fail);
  // The page list shows which pages have changed since publishing: fresh whenever it's opened.
  useEffect(() => { if (tab === 'pages') void refreshPages(); }, [tab]);
  const reloadPage = () => siteId && pageId && api.page(siteId, pageId).then((p) => { setPage(p); setReloadKey((k) => k + 1); }, fail);

  // ------------------------------------------------------------------ saving values

  const pending = useRef(new Map<string, Section>());
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const flush = async () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
    if (!siteId || !pending.current.size) return;
    const batch = [...pending.current.values()];
    pending.current.clear();
    setSave('saving');
    try {
      await Promise.all(batch.map((s) => api.updateSection(siteId, s.id, { values: s.values })));
      setSave(pending.current.size ? 'unsaved' : 'saved');
    } catch (e) {
      for (const s of batch) if (!pending.current.has(s.id)) pending.current.set(s.id, s);
      setSave('error');
      setError(describe(e));
    }
  };

  // Finish saving before leaving the page (another page in the app, or closing the tab).
  useEffect(() => onLeave(flush), [siteId, pageId]);
  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => {
      if (pending.current.size) e.preventDefault();
    };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, []);

  const setValues = (id: string, values: Values) => {
    if (!page) return;
    const sections = page.sections.map((s) => (s.id === id ? { ...s, values } : s));
    setPage({ ...page, sections });
    pending.current.set(id, sections.find((s) => s.id === id)!);
    setSave('unsaved');
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => void flush(), SAVE_DELAY);
  };

  // ------------------------------------------------------------------ structure (saved at once)

  const run = async (action: () => Promise<void>) => {
    setError(null);
    await flush();
    try {
      await action();
    } catch (e) {
      fail(e);
      if (siteId && pageId) api.page(siteId, pageId).then(setPage, fail);
    }
  };

  const addSection = (componentId: string, position?: number, preset?: Preset, variant?: string | null) =>
    run(async () => {
      if (!siteId || !page) return;
      // Below the selected section; otherwise at the end of the page, above its footer.
      const footer = page.sections.findIndex((s) => byId.get(s.component)?.placement === 'footer');
      const end = footer === -1 ? page.sections.length : footer;
      const at = position ?? (selected ? page.sections.findIndex((s) => s.id === selected) + 1 : end);
      const section = await api.addSection(siteId, page.id, componentId, at, preset?.values, preset ? preset.variant : variant);
      setPage((p) => {
        if (!p) return p;
        const sections = [...p.sections];
        sections.splice(at, 0, section);
        return { ...p, sections };
      });
      setSelected(section.id);
      setAdding(false);
    });

  const chooseLayout = (componentId: string, at?: number) => {
    const component = byId.get(componentId);
    if (component && (component.variations?.length ?? 0) > 1) setChoosing({ component: componentId, at });
    else void addSection(componentId, at);
  };

  const moveSection = (from: number, to: number) =>
    run(async () => {
      if (!siteId || !page || to < 0 || to >= page.sections.length) return;
      const sections = [...page.sections];
      const [moved] = sections.splice(from, 1);
      sections.splice(to, 0, moved!);
      setPage({ ...page, sections });
      await api.orderSections(siteId, page.id, sections.map((s) => s.id));
    });

  const duplicateSection = (id: string) =>
    run(async () => {
      if (!siteId || !page) return;
      const copy = await api.copySection(siteId, id);
      setPage((p) => {
        if (!p) return p;
        const sections = [...p.sections];
        sections.splice(sections.findIndex((s) => s.id === id) + 1, 0, copy);
        return { ...p, sections };
      });
      setSelected(copy.id);
    });

  const deleteSection = (id: string) =>
    run(async () => {
      if (!siteId || !page) return;
      const s = page.sections.find((x) => x.id === id);
      const name = s ? (byId.get(s.component)?.name ?? s.component) : 'this section';
      if (!confirm(`Delete ${name}? This can't be undone.`)) return;
      pending.current.delete(id);
      await api.deleteSection(siteId, id);
      setPage((p) => p && { ...p, sections: p.sections.filter((x) => x.id !== id) });
      if (selected === id) setSelected(null);
    });

  const setVariant = (id: string, variant: string | null) =>
    run(async () => {
      if (!siteId || !page) return;
      const updated = await api.updateSection(siteId, id, variant ? { variant } : { clear_variant: true });
      setPage((p) => p && { ...p, sections: p.sections.map((s) => (s.id === id ? { ...s, variant: updated.variant } : s)) });
    });

  // ------------------------------------------------------------------ saved sections

  const savePreset = (section: Section) =>
    run(async () => {
      if (!siteId) return;
      const name = prompt('Name this saved section (it appears in the palette under Saved):',
                          `${byId.get(section.component)?.name ?? 'Section'} – ${page?.title ?? ''}`.trim());
      if (!name?.trim()) return;
      const preset = await api.savePreset(siteId, { name: name.trim(), component: section.component,
                                                    values: section.values, variant: section.variant });
      setPresets((list) => [...list, preset].sort((a, b) => a.name.localeCompare(b.name)));
    });

  const deletePreset = (preset: Preset) =>
    run(async () => {
      if (!siteId || !confirm(`Remove "${preset.name}" from the palette? Sections already on pages stay.`)) return;
      await api.deletePreset(siteId, preset.id);
      setPresets((list) => list.filter((p) => p.id !== preset.id));
    });

  // ------------------------------------------------------------------ pages

  const savePage = async (changes: Partial<Pick<PageDetail, 'title' | 'slug' | 'status' | 'seo' | 'blog'>>) => {
    if (!siteId || !page) return;
    setPageError(null);
    try {
      const updated = await api.updatePage(siteId, page.id, changes);
      setPage((p) => p && { ...p, title: updated.title, slug: updated.slug, status: updated.status, seo: updated.seo, blog: updated.blog });
      if ('blog' in changes) setReloadKey((k) => k + 1);
      refreshPages();
    } catch (e) {
      setPageError(describe(e));
    }
  };

  const createPage = (title: string) =>
    run(async () => {
      if (!siteId) return;
      const created = await api.createPage(siteId, title);
      setNewPageTitle(null);
      await refreshPages();
      setTab('sections');
      navigate(`/pages/${siteId}/${created.id}`);
    });

  const duplicatePage = () =>
    run(async () => {
      if (!siteId || !page) return;
      const copy = await api.duplicatePage(siteId, page.id);
      await refreshPages();
      navigate(`/pages/${siteId}/${copy.id}`);
    });

  const deletePage = () =>
    run(async () => {
      if (!siteId || !page || !confirm(`Delete the page "${page.title}" and all its sections?`)) return;
      await api.deletePage(siteId, page.id);
      await refreshPages();
      navigate(`/pages/${siteId}`);
    });

  // ------------------------------------------------------------------ render

  if (sites && !sites.length)
    return <main class="content"><div class="empty"><h2>No sites yet</h2><p>Start one from a template: open <strong>Templates</strong>, choose one and press <strong>Start a new site with it</strong>.</p></div></main>;

  const current = page?.sections.find((s) => s.id === selected) ?? null;
  const component = current ? byId.get(current.component) : undefined;
  const colors = Object.keys(site?.theme.colors?.light ?? {});
  const saveLabel = { saved: 'All changes saved', saving: 'Saving…', unsaved: 'Unsaved changes', error: "Couldn't save" }[save];

  if (visualMode && siteId && page && site) {
    const Visual = visualModule?.VisualEditor;
    return Visual ? (
      <Visual key={page.id} siteId={siteId} page={page} components={byId}
              ctx={{ siteId: site.id, base: site.preview_base, assets, pages: pages ?? [], colors, collections, pageId: page?.id }}
              pageSwitcher={(
                <label class="site-picker">
                  <span class="panel-title">Page</span>
                  <select value={page.id} onChange={(e) => navigate(`/pages/${siteId}/${e.currentTarget.value}`)}>
                    {(pages ?? []).map((p) => <option key={p.id} value={p.id}>{p.title}{p.visual ? '' : ' (sections)'}</option>)}
                  </select>
                </label>
              )}
              onConverted={() => void refreshPages()}
              onExit={() => { setDesigning(false); void refreshPages(); api.page(siteId, page.id).then(setPage, () => undefined); }} />
    ) : <main class="content"><p class="muted">Opening the visual editor…</p></main>;
  }

  const choosingComponent = choosing ? byId.get(choosing.component) : undefined;
  return (
    <div class="editor" style={{ '--ed-left': `${leftWidth}px`, '--ed-right': `${rightWidth}px` }}>
      {choosing && choosingComponent && siteId && page && (
        <LayoutDialog siteId={siteId} pageId={page.id} component={choosingComponent} onClose={() => setChoosing(null)}
                      onPick={(variant) => { const c = choosing; setChoosing(null); void addSection(c.component, c.at, undefined, variant); }} />
      )}
      <aside class="editor__left" aria-label="Pages and sections">
        {sites && sites.length > 1 && (
          <label class="site-picker">
            <span class="panel-title">Site</span>
            <select value={siteId} onChange={(e) => navigate(`/pages/${e.currentTarget.value}`)}>
              {sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
        )}
        <div class="tabs" role="tablist" aria-label="Show">
          <button type="button" role="tab" aria-selected={tab === 'sections'} onClick={() => setTab('sections')}>Sections</button>
          <button type="button" role="tab" aria-selected={tab === 'pages'} onClick={() => setTab('pages')}>
            Pages{pages ? ` (${pages.length})` : ''}
          </button>
        </div>

        {tab === 'pages' ? (
          <div class="editor__scroll">
            <ul class="page-list">
              {(pages ?? []).map((p) => (
                <li key={p.id}>
                  <button type="button" class={`page-list__item${p.id === pageId ? ' is-active' : ''}`}
                          aria-current={p.id === pageId ? 'page' : undefined}
                          onClick={() => navigate(`/pages/${siteId}/${p.id}`)}>
                    <span class="page-list__title">
                      {p.title}
                      {p.is_item_template ? <span class="badge">Item page</span> : p.status === 'draft' && <span class="badge">Draft</span>}
                      {p.hold ? <span class="badge badge--hold">Held back</span> : p.changed && p.status === 'published' && <span class="badge badge--changed" title="Different from what's on the site">Changed</span>}
                    </span>
                    <span class="page-list__meta">{p.slug} · {p.visual ? 'designed visually' : `${p.section_count} sections`}</span>
                  </button>
                </li>
              ))}
            </ul>
            {newPageTitle === null ? (
              <button type="button" class="btn btn--block" onClick={() => setNewPageTitle('')}>New page</button>
            ) : (
              <form class="new-page" onSubmit={(e) => { e.preventDefault(); if (newPageTitle.trim()) void createPage(newPageTitle); }}>
                <label class="field">
                  <span>New page title</span>
                  <input autoFocus value={newPageTitle} onInput={(e) => setNewPageTitle(e.currentTarget.value)} />
                </label>
                <div class="actions">
                  <button type="submit" class="btn btn--primary" disabled={!newPageTitle.trim()}>Create</button>
                  <button type="button" class="btn" onClick={() => setNewPageTitle(null)}>Cancel</button>
                </div>
              </form>
            )}
          </div>
        ) : (
          <div class="editor__scroll">
            {page && (
              <Outline sections={page.sections} components={byId} selected={selected} onSelect={setSelected}
                       onMove={(f, t) => void moveSection(f, t)}
                       onDropComponent={(c, at) => chooseLayout(c, at)}
                       onDuplicate={(id) => void duplicateSection(id)} onDelete={(id) => void deleteSection(id)} />
            )}
            {adding ? (
              <div class="palette-wrap">
                <div class="palette-wrap__head">
                  <h2 class="panel-title">Add a section{selected ? ' below the selected one' : ''}</h2>
                  <button type="button" class="icon-btn" aria-label="Close" onClick={() => setAdding(false)}>✕</button>
                </div>
                <Palette components={components} onAdd={(id) => chooseLayout(id)}
                         presets={presets.filter((p) => byId.has(p.component))}
                         onAddPreset={(p) => void addSection(p.component, undefined, p)}
                         onDeletePreset={(p) => void deletePreset(p)} />
              </div>
            ) : (
              <button type="button" class="btn btn--block btn--add" onClick={() => setAdding(true)}>＋ Add section</button>
            )}
          </div>
        )}
      </aside>

      <Resizer label="Resize the left panel" value={leftWidth} min={220} max={520} onChange={setLeftWidth} />

      <section class="editor__main" aria-label="Preview">
        <div class="preview-bar">
          <div class="preview-bar__title">
            <h1>{page?.title ?? '…'}</h1>
            {page && <span class="muted small">{page.slug}</span>}
            <span class={`save-state save-state--${save}`} role="status">{saveLabel}</span>
          </div>
          <div class="segmented" role="group" aria-label="Preview width">
            {(Object.keys(WIDTHS) as Width[]).map((w) => (
              <button key={w} type="button" aria-pressed={width === w} onClick={() => setWidth(w)}>{humanise(w)}</button>
            ))}
          </div>
          <div class="actions">
            <button type="button" class="btn" onClick={() => setReloadKey((k) => k + 1)}>Reload</button>
            {siteId && page && (
              <a class="btn" href={api.siteUrl(siteId, page.slug)} target="_blank" rel="noopener">Open ↗</a>
            )}
          </div>
        </div>
        {error && <div class="editor__notice"><Notice tone="error">{error}</Notice></div>}
        <div class="preview-stage">
          {siteId && page && (
            <Preview siteId={siteId} pageId={page.id} sections={page.sections} selected={selected}
                     onSelect={(id) => { setSelected(id); if (id) setTab('sections'); }}
                     width={WIDTHS[width]} reloadKey={reloadKey} />
          )}
        </div>
      </section>

      <Resizer label="Resize the right panel" value={rightWidth} min={280} max={600} invert onChange={setRightWidth} />

      <aside class="editor__right" aria-label={current ? 'Section' : 'Page settings'}>
        <div class="side-head">
          {current ? (
            <>
              <button type="button" class="link-btn" onClick={() => setSelected(null)}>← Page settings</button>
              <div class="side-head__row">
                <h2>{component?.name ?? current.component}</h2>
                {component && <button type="button" class="btn btn--small" onClick={() => void savePreset(current)}
                                      title="Keep this section, as it is now, in the palette">Save to palette</button>}
              </div>
            </>
          ) : (
            <h2>Page settings</h2>
          )}
        </div>
        <div class="editor__scroll">
          {current && component && site && (
            <SectionFields key={current.id} component={component} section={current}
                           ctx={{ siteId: site.id, base: site.preview_base, assets, pages: pages ?? [], colors, collections, pageId: page?.id }}
                           onValues={(v) => setValues(current.id, v)}
                           onVariant={(v) => void setVariant(current.id, v)} />
          )}
          {current && !component && (
            <Notice tone="error">This section uses {current.component}, which isn't installed. You can delete it or leave it.</Notice>
          )}
          {!current && page && (
            <PageSettings page={page} isOnlyPage={(pages?.length ?? 0) <= 1} error={pageError} collections={collections}
                          siteId={siteId ?? ""} onRestored={() => { void reloadPage(); void refreshPages(); }}
                          onHold={(hold) => { setPage((p) => p && { ...p, hold }); void refreshPages(); }}
                          onSave={(c) => void savePage(c)} onDuplicate={() => void duplicatePage()}
                          onDesign={page.is_item_template ? undefined : () => setDesigning(true)}
                          onDelete={() => void deletePage()} />
          )}
        </div>
      </aside>
    </div>
  );
}

/** A drag handle between panels. Arrow keys work too. */
function Resizer({ label, value, min, max, invert = false, onChange }: {
  label: string; value: number; min: number; max: number; invert?: boolean; onChange: (v: number) => void;
}) {
  const start = useRef<{ x: number; w: number } | null>(null);
  const clamp = (v: number) => Math.max(min, Math.min(max, Math.round(v)));
  const sign = invert ? -1 : 1;
  return (
    <button type="button" class="resizer" aria-label={label}
            onPointerDown={(e) => { start.current = { x: e.clientX, w: value }; e.currentTarget.setPointerCapture(e.pointerId); }}
            onPointerMove={(e) => { if (start.current) onChange(clamp(start.current.w + sign * (e.clientX - start.current.x))); }}
            onPointerUp={() => { start.current = null; }}
            onKeyDown={(e) => {
              if (e.key === 'ArrowLeft') onChange(clamp(value - 16 * sign));
              if (e.key === 'ArrowRight') onChange(clamp(value + 16 * sign));
            }} />
  );
}
