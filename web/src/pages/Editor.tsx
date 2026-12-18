/**
 * The page editor (0.30: simple at first glance).
 *
 *   ┌ Sections ┐┌ page ▾ · widths · Design visually · Page settings · Pages ┐┌ How to ┐
 *   │ outline  ││ preview                                 ││  (a section opens here,
 *   │ + Add    ││                                         ││   over How to)
 *   └──────────┘└─────────────────────────────────────────┘└────────┘
 *
 * Typing changes the page here at once; the preview follows a moment later, and each changed
 * section is saved shortly after you stop typing. Adding, moving, copying and deleting sections
 * are saved straight away.
 */

import type { ComponentChildren } from 'preact';
import { Modal, openDrawer, Pages, toCss, Workspace, type PanelContent } from '@studioapps/ui';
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
import { helpFor } from '../sides';

type Width = 'desktop' | 'tablet' | 'phone';
const WIDTHS: Record<Width, string> = { desktop: '100%', tablet: '820px', phone: '390px' };
const isWidth = oneOf<Width>('desktop', 'tablet', 'phone');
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
  const [open, setOpen] = useState<'settings' | 'pages' | null>(null);
  // The visual editor (GrapesJS) is loaded only when a page is designed visually.
  const [designing, setDesigning] = useState(false);
  const [visualModule, setVisualModule] = useState<typeof import('../visual/VisualEditor') | null>(null);
  const visualMode = Boolean(page && !page.is_item_template && (page.visual || designing));
  useEffect(() => {
    if (visualMode && !visualModule) void import('../visual/VisualEditor').then(setVisualModule, (e: Error) => setError(e.message));
  }, [visualMode]);
  useEffect(() => setDesigning(false), [pageId]);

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
  const context = site && { siteId: site.id, base: site.preview_base, assets, pages: pages ?? [], colors, collections, pageId: page?.id };

  // At first glance (0.30): the page's sections on the left, the page in the middle, how to on
  // the right. A section opens in a pop-up docked on the right, so the preview stays in view
  // while it changes; the page's own settings, and the list of pages, open from the bar.
  const left: PanelContent = {
    title: 'Sections',
    count: page?.sections.length,
    body: (
      <div class="ed-sections">
        {sites && sites.length > 1 && (
          <label class="site-picker">
            <span class="panel-title">Site</span>
            <select value={siteId} onChange={(e) => navigate(`/pages/${e.currentTarget.value}`)}>
              {sites.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
        )}
        {page && (
          <Outline sections={page.sections} components={byId} selected={selected} onSelect={(id) => { setSelected(id); openDrawer(null); }}
                   onMove={(f, t) => void moveSection(f, t)}
                   onDropComponent={(c, at) => chooseLayout(c, at)}
                   onDuplicate={(id) => void duplicateSection(id)} onDelete={(id) => void deleteSection(id)} />
        )}
        <button type="button" class="btn btn--block btn--add" onClick={() => { setAdding(true); openDrawer(null); }}>＋ Add section</button>
      </div>
    ),
  };

  return (
    <Workspace left={left} right={helpFor('/pages')}>
      <main class="content ed-main" aria-label="Preview">
        {choosing && choosingComponent && siteId && page && (
          <LayoutDialog siteId={siteId} pageId={page.id} component={choosingComponent} onClose={() => setChoosing(null)}
                        onPick={(variant) => { const c = choosing; setChoosing(null); void addSection(c.component, c.at, undefined, variant); }} />
        )}
        <div class="preview-bar">
          <div class="preview-bar__title">
            <label class="ed-page-pick">
              <span class="sr-only">Page</span>
              <select value={pageId ?? ''} onChange={(e) => navigate(`/pages/${siteId}/${e.currentTarget.value}`)} aria-label="Page">
                {(pages ?? []).map((p) => <option key={p.id} value={p.id}>{p.title}</option>)}
              </select>
            </label>
            {page && <span class="muted small">{page.slug}{page.status === 'draft' ? ' · draft' : ''}</span>}
            <span class={`save-state save-state--${save}`} role="status">{saveLabel}</span>
          </div>
          <div class="segmented" role="group" aria-label="Preview width">
            {(Object.keys(WIDTHS) as Width[]).map((w) => (
              <button key={w} type="button" aria-pressed={width === w} onClick={() => setWidth(w)}>{humanise(w)}</button>
            ))}
          </div>
          <div class="actions">
            {page && !page.is_item_template && (
              <button type="button" class="btn" onClick={() => { setOpen(null); setDesigning(true); }}
                      title="Design this page on a canvas: move things, change text in place, and style it. You can come back to sections later."><span class="lbl-long">Design visually</span><span class="lbl-short">Visual</span></button>
            )}
            <button type="button" class="btn" disabled={!page} onClick={() => setOpen('settings')}><span class="lbl-long">Page settings</span><span class="lbl-short">Settings</span></button>
            <button type="button" class="btn" onClick={() => { void refreshPages(); setOpen('pages'); }}>Pages</button>
            {siteId && page && <a class="btn" href={api.siteUrl(siteId, page.slug)} target="_blank" rel="noopener" title="Open the page as visitors see it" aria-label="Open the page as visitors see it"><span class="lbl-long">Open </span>↗</a>}
          </div>
        </div>
        {error && <div class="editor__notice"><Notice tone="error">{error}</Notice></div>}
        <div class="preview-stage">
          {siteId && page && (
            <Preview siteId={siteId} pageId={page.id} sections={page.sections} selected={selected}
                     onSelect={setSelected} width={WIDTHS[width]} reloadKey={reloadKey} />
          )}
        </div>
      </main>

      {current && (
        <SidePop title={component?.name ?? current.component} onClose={() => setSelected(null)}
                 actions={component && <button type="button" class="btn btn--small" onClick={() => void savePreset(current)}
                                               title="Keep this section, as it is now, to add again from + Add section">Save to palette</button>}>
          {component && context && (
            <SectionFields key={current.id} component={component} section={current} ctx={context}
                           onValues={(v) => setValues(current.id, v)}
                           onVariant={(v) => void setVariant(current.id, v)} />
          )}
          {!component && (
            <Notice tone="error">This section uses {current.component}, which isn't installed. You can delete it or leave it.</Notice>
          )}
        </SidePop>
      )}

      {adding && (
        <Modal title={`Add a section${selected ? ' below the selected one' : ''}`} onClose={() => setAdding(false)}
               intro="Choose what kind of section. You choose its layout next, if it has more than one.">
          <div class="ui-modal__body ed-palette">
            <Palette components={components} onAdd={(id) => { setAdding(false); chooseLayout(id); }}
                     presets={presets.filter((p) => byId.has(p.component))}
                     onAddPreset={(p) => void addSection(p.component, undefined, p)}
                     onDeletePreset={(p) => void deletePreset(p)} />
          </div>
        </Modal>
      )}

      {open === 'settings' && page && (
        <Modal title={`Page settings: ${page.title}`} onClose={() => setOpen(null)}>
          <div class="ui-modal__body ed-page-settings">
            <PageSettings page={page} isOnlyPage={(pages?.length ?? 0) <= 1} error={pageError} collections={collections}
                          siteId={siteId ?? ''} onRestored={() => { void reloadPage(); void refreshPages(); }}
                          onHold={(hold) => { setPage((p) => p && { ...p, hold }); void refreshPages(); }}
                          onSave={(c) => void savePage(c)} onDuplicate={() => { setOpen(null); void duplicatePage(); }}
                          onDesign={page.is_item_template ? undefined : () => { setOpen(null); setDesigning(true); }}
                          onDelete={() => { setOpen(null); void deletePage(); }} />
          </div>
        </Modal>
      )}

      {open === 'pages' && (
        <Modal title="Pages" onClose={() => { setOpen(null); setNewPageTitle(null); }} intro="Click a page to work on it.">
          <div class="ui-modal__body">
            <Pages items={pages ?? []} row={50} head={0}>
              {(shown) => (
                <ul class="page-list">
                  {shown.map((p) => (
                    <li key={p.id}>
                      <button type="button" class={`page-list__item${p.id === pageId ? ' is-active' : ''}`}
                              aria-current={p.id === pageId ? 'page' : undefined}
                              onClick={() => { setOpen(null); navigate(`/pages/${siteId}/${p.id}`); }}>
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
              )}
            </Pages>
          </div>
          <div class="ui-modal__foot">
            {newPageTitle === null ? (
              <button type="button" class="btn btn--primary" onClick={() => setNewPageTitle('')}>New page</button>
            ) : (
              <form class="new-page new-page--inline" onSubmit={(e) => { e.preventDefault(); if (newPageTitle.trim()) { setOpen(null); void createPage(newPageTitle); } }}>
                <label class="field">
                  <span>New page title</span>
                  <input autoFocus value={newPageTitle} onInput={(e) => setNewPageTitle(e.currentTarget.value)} />
                </label>
                <button type="submit" class="btn btn--primary" disabled={!newPageTitle.trim()}>Create</button>
                <button type="button" class="btn" onClick={() => setNewPageTitle(null)}>Cancel</button>
              </form>
            )}
          </div>
        </Modal>
      )}
    </Workspace>
  );
}

/**
 * A pop-up docked on the right, over the How to panel, for one section's fields. It doesn't
 * cover the page, so the preview shows each change as it's typed. Escape or ✕ closes it.
 */
function SidePop({ title, actions, onClose, children }: {
  title: string; actions?: ComponentChildren; onClose: () => void; children: ComponentChildren;
}) {
  const box = useRef<HTMLElement>(null);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      // Escape closes it, unless a dialog opened from it (a picture picker, say) is on top.
      if (e.key === 'Escape' && !document.querySelector('dialog[open]')) onClose();
    };
    addEventListener('keydown', key);
    box.current?.querySelector<HTMLElement>('input, textarea, select, [contenteditable="true"]')?.focus({ preventScroll: true });
    // The pop-up is wider than How to, so the page column gives up the difference and stays in view (0.32).
    // (Below 1400px the stylesheet already narrows the page.)
    const workspace = box.current?.closest<HTMLElement>('.workspace');
    const main = workspace?.querySelector<HTMLElement>(':scope > .ed-main');
    const fit = () => {
      if (!main || !box.current) return;
      main.style.maxWidth = '';
      if (workspace?.classList.contains('workspace--narrow')) return;
      // In the app's own pixels (the screen's differ when the app is scaled to fit).
      const room = main.getBoundingClientRect();
      // (The pop-up is fixed to the right edge; measured by its width, as it slides in.)
      const overlap = toCss(room.right) - (toCss(document.documentElement.clientWidth) - box.current.offsetWidth);
      if (overlap > 0) main.style.maxWidth = `${Math.floor(toCss(room.width) - overlap)}px`;
    };
    fit();
    const observer = workspace ? new ResizeObserver(fit) : null;
    if (workspace) observer?.observe(workspace);
    return () => { removeEventListener('keydown', key); observer?.disconnect(); if (main) main.style.maxWidth = ''; };
  }, []);
  return (
    <section class="side-pop" role="dialog" aria-label={title} ref={box}>
      <header class="side-pop__head">
        <h2>{title}</h2>
        {actions}
        <button type="button" class="ui-modal__close side-pop__close" aria-label="Close" onClick={onClose}>✕</button>
      </header>
      <div class="side-pop__body">{children}</div>
    </section>
  );
}
