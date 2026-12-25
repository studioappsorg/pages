/**
 * The page editor. One bar (0.40), and the section being worked on is always open beside the page.
 *
 *   ┌ Home ▾ · Posts · Manage ▾                              Preview ▾ · Publish ┐
 *   ├ Sections ┬ preview                                  ┬ the section's fields ┤
 *   │ outline  │                                          │                      │
 *   │ + Add    │                                          │                      │
 *   └──────────┴──────────────────────────────────────────┴──────────────────────┘
 *
 * It opens on the page and section you last worked on, or the page's navigation bar. Where there
 * isn't room (a phone), a section opens over the page when it's tapped, and closes again.
 *
 * Typing changes the page here at once; the preview follows a moment later, and each changed
 * section is saved shortly after you stop typing. Adding, moving, copying and deleting sections
 * are saved straight away.
 */

import type { ComponentChildren } from 'preact';
import { Menu, MenuAction, Modal, openDrawer, toCss, Workspace, type PanelContent } from '@studioapps/ui';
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
import { AllPages } from '../editor/AllPages';
import { PageBadges } from '../editor/PageBadges';
import { Preview } from '../editor/Preview';
import { useDarkImages } from '../media/DarkVersion';
import { navigate, onLeave } from '../router';
import { useAdvanced } from '../advanced';
import { CheckIcon } from '../icons';
import { AppBar } from '../nav';
import { getPref, oneOf, setPref, usePref } from '../prefs';
import { describe, humanise, Notice } from '../ui';

type Width = 'desktop' | 'tablet' | 'phone';
const WIDTHS: Record<Width, string> = { desktop: '100%', tablet: '820px', phone: '390px' };
/** Which colours the preview shows; auto is the device's own. */
type Mode = 'auto' | 'light' | 'dark';
const isMode = (v: unknown): v is Mode => v === 'auto' || v === 'light' || v === 'dark';
/** Just past the widths where sections go to fewer columns, so Desktop shows the desktop layout. */
const DRAW_AT: Partial<Record<Width, number>> = { desktop: 1000, tablet: 720 };
const isWidth = oneOf<Width>('desktop', 'tablet', 'phone');
const SAVE_DELAY = 700;

/** The sections last worked on, newest first, one a page: [page, section]. */
const WORKED_ON = 'worked-on';
const KEEP = 20;
type WorkedOn = Array<[string, string]>;
const isWorkedOn = (v: unknown): v is WorkedOn =>
  Array.isArray(v) && v.every((x) => Array.isArray(x) && x.length === 2 && x.every((y) => typeof y === 'string'));
const workedOn = () => getPref<WorkedOn>(WORKED_ON, [], isWorkedOn);
const remember = (page: string, section: string) =>
  setPref(WORKED_ON, [[page, section], ...workedOn().filter(([p]) => p !== page)].slice(0, KEEP));

/** Is there room for the section beside the page? Keep in step with .side-pop--docked in styles.css. */
const ROOM = window.matchMedia('(min-width: 1000px)');
function useRoom(): boolean {
  const [room, setRoom] = useState(ROOM.matches);
  useEffect(() => {
    const changed = () => setRoom(ROOM.matches);
    ROOM.addEventListener('change', changed);
    return () => ROOM.removeEventListener('change', changed);
  }, []);
  return room;
}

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
  const room = useRoom();
  const [popped, setPopped] = useState(false); // without room: the section is open over the page
  const chosen = useRef(false); // picked by you, rather than opened for you
  const advanced = useAdvanced();
  const choose = (id: string) => {
    chosen.current = true;
    setSelected(id);
    setPopped(true);
    openDrawer(null);
  };
  const [error, setError] = useState<string | null>(null);
  const [pageError, setPageError] = useState<string | null>(null);
  const [save, setSave] = useState<SaveState>('saved');
  const [reloadKey, setReloadKey] = useState(0);
  const [adding, setAdding] = useState(false);
  // Adding a section with more than one layout: which one, and where it goes.
  const [choosing, setChoosing] = useState<{ component: string; at?: number } | null>(null);
  const [newPageTitle, setNewPageTitle] = useState<string | null>(null);

  const [width, setWidth] = usePref<Width>('preview-width', 'desktop', isWidth);
  const [mode, setMode] = usePref<Mode>('preview-mode', 'auto', isMode);
  const shownMode = mode === 'auto' ? (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light') : mode;
  const dark = useDarkImages(siteId);
  const [open, setOpen] = useState<'settings' | 'pages' | null>(null);
  const [ticked, setTicked] = useState<Set<string>>(new Set()); // in All pages, to delete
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
      const last = workedOn().map(([id]) => pages.find((p) => p.id === id)).find(Boolean);
      const home = last ?? pages.find((p) => p.slug === '/') ?? pages[0]!;
      navigate(`/pages/${siteId}/${home.id}`, { replace: true });
    }
  }, [siteId, pageId, pages]);

  useEffect(() => {
    if (!siteId || !pageId) return;
    setPage(null);
    setSelected(null);
    setPopped(false);
    chosen.current = false;
    setPageError(null);
    api.page(siteId, pageId).then(setPage, fail);
  }, [siteId, pageId]);

  // There's always a section open: the last one worked on here, or the navigation bar.
  useEffect(() => {
    if (!page || page.id !== pageId || !components.length || page.sections.some((s) => s.id === selected)) return;
    const last = workedOn().find(([id]) => id === page.id)?.[1];
    const open = page.sections.find((s) => s.id === last)
      ?? page.sections.find((s) => byId.get(s.component)?.placement === 'header' && s.component !== 'core/announcement')
      ?? page.sections[0];
    setSelected(open?.id ?? null);
  }, [page, components, selected]);
  useEffect(() => {
    if (chosen.current && page && selected && page.sections.some((s) => s.id === selected)) remember(page.id, selected);
  }, [selected, page?.id]);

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
      const below = chosen.current ? selected : null;
      // Below the section you chose; otherwise at the end of the page. Always above its footer.
      const footer = page.sections.findIndex((s) => byId.get(s.component)?.placement === 'footer');
      const end = footer === -1 ? page.sections.length : footer;
      // An announcement goes above everything, the navigation bar included (the server does the same).
      const at = componentId === 'core/announcement' ? 0 : position ?? (below ? Math.min(page.sections.findIndex((s) => s.id === below) + 1, end) : end);
      const section = await api.addSection(siteId, page.id, componentId, at, preset?.values, preset ? preset.variant : variant);
      setPage((p) => {
        if (!p) return p;
        const sections = [...p.sections];
        sections.splice(at, 0, section);
        return { ...p, sections };
      });
      choose(section.id);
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
      choose(copy.id);
    });

  const deleteSection = (id: string) =>
    run(async () => {
      if (!siteId || !page) return;
      const s = page.sections.find((x) => x.id === id);
      const name = s ? (byId.get(s.component)?.name ?? s.component) : 'this section';
      const shared = s && byId.get(s.component)?.placement !== undefined && byId.get(s.component)?.placement !== 'main';
      if (!confirm(`Delete ${name}${shared ? ' from every page' : ''}? This can't be undone.`)) return;
      pending.current.delete(id);
      await api.deleteSection(siteId, id);
      setPage((p) => p && { ...p, sections: p.sections.filter((x) => x.id !== id) });
      if (selected === id) {
        const at = page.sections.findIndex((x) => x.id === id);
        const next = page.sections[at + 1] ?? page.sections[at - 1];
        setPopped(false);
        setSelected(next?.id ?? null);
      }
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

  const closePages = () => {
    setOpen(null);
    setNewPageTitle(null);
    setTicked(new Set());
    setPageError(null);
  };

  /** From All pages: one, or everything ticked. Together or not at all. */
  const deletePages = async (gone: PageSummary[]) => {
    if (!siteId || !gone.length) return;
    const names = gone.slice(0, 12).map((p) => `• ${p.title}`).join('\n') + (gone.length > 12 ? `\n…and ${gone.length - 12} more` : '');
    const what = gone.length === 1 ? 'this page' : `these ${gone.length} pages`;
    if (!confirm(`Delete ${what} and everything on ${gone.length === 1 ? 'it' : 'them'}? This can't be undone.\n\n${names}`)) return;
    setPageError(null);
    await flush();
    try {
      await api.deletePages(siteId, gone.map((p) => p.id));
      setTicked(new Set());
      await refreshPages();
      if (gone.some((p) => p.id === pageId)) navigate(`/pages/${siteId}`);
      else setReloadKey((k) => k + 1); // the menu may have lost an entry
    } catch (e) {
      setPageError(describe(e));
    }
  };

  // ------------------------------------------------------------------ render

  if (sites && !sites.length)
    return <><AppBar /><main class="content"><div class="empty"><h2>No sites yet</h2><p>Start one from a template: open <strong>Templates</strong>, choose one and press <strong>Start a new site with it</strong>.</p></div></main></>;

  const current = page?.sections.find((s) => s.id === selected) ?? null;
  const component = current ? byId.get(current.component) : undefined;
  const colors = Object.keys(site?.theme.colors?.light ?? {});
  const saveLabel = { saved: 'All changes saved', saving: 'Saving…', unsaved: 'Unsaved changes', error: "Couldn't save" }[save];

  const list = pages ?? [];
  const inMenu = list.slice(0, IN_MENU);
  const here = list.find((p) => p.id === pageId);
  if (here && !inMenu.includes(here)) inMenu[IN_MENU - 1] = here;
  const pageMenu = (
    <Menu key="page" path={pageId} active label={<><span class="sr-only">Page: </span><span class="page-menu__name">{here?.title ?? 'Pages'}</span></>}>
      {inMenu.map((p) => (
        <button key={p.id} type="button" role="menuitem" class={`app-menu__item app-menu__action page-menu__item${p.id === pageId ? ' is-active' : ''}`}
                aria-current={p.id === pageId ? 'page' : undefined} onClick={() => navigate(`/pages/${siteId}/${p.id}`)}>
          <span class="app-menu__label">{p.title}</span><PageBadges p={p} brief />
        </button>
      ))}
      {list.length > 1 && <MenuAction label={`All ${list.length} pages`} onClick={() => { void refreshPages(); setOpen('pages'); }} />}
      <hr class="page-menu__line" />
      <MenuAction label="New page" onClick={() => { setNewPageTitle(''); setOpen('pages'); }} />
      {page && !visualMode && <MenuAction label="Page settings" onClick={() => setOpen('settings')} />}
      {page && !visualMode && advanced && !page.is_item_template && (
        <MenuAction label="Design visually" onClick={() => { setOpen(null); setDesigning(true); }} />
      )}
    </Menu>
  );

  const pagesModal = open === 'pages' && (
    <Modal title="Pages" onClose={closePages} intro="Click a page to work on it, or tick the ones you don't need and delete them.">
      <div class="ui-modal__body">
        {pageError && <Notice tone="error">{pageError}</Notice>}
        <AllPages pages={pages ?? []} current={pageId} chosen={ticked} onChosen={setTicked}
                  onOpen={(id) => { closePages(); navigate(`/pages/${siteId}/${id}`); }} onDelete={(gone) => void deletePages(gone)} />
      </div>
      <div class="ui-modal__foot">
        {ticked.size > 0 ? (
          <>
            <button type="button" class="btn btn--danger" onClick={() => void deletePages(list.filter((p) => ticked.has(p.id)))}>
              Delete {ticked.size === 1 ? '1 page' : `${ticked.size} pages`}
            </button>
            <button type="button" class="btn" onClick={() => setTicked(new Set())}>Clear selection</button>
          </>
        ) : newPageTitle === null ? (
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
  );

  if (visualMode && siteId && page && site) {
    const Visual = visualModule?.VisualEditor;
    return <><AppBar page={pageMenu} />{pagesModal}{Visual ? (
      <Visual key={page.id} siteId={siteId} page={page} components={byId}
              ctx={{ siteId: site.id, base: site.preview_base, assets, pages: pages ?? [], colors, collections, pageId: page?.id, dark }}
              onConverted={() => void refreshPages()}
              onExit={() => { setDesigning(false); void refreshPages(); api.page(siteId, page.id).then(setPage, () => undefined); }} />
    ) : <main class="content"><p class="muted">Opening the visual editor…</p></main>}</>;
  }

  const choosingComponent = choosing ? byId.get(choosing.component) : undefined;
  const context = site && { siteId: site.id, base: site.preview_base, assets, pages: pages ?? [], colors, collections, pageId: page?.id, dark };

  const status = <span class={`save-state save-state--${save}`} role="status">{saveLabel}</span>;
  const previewMenu = page && (
    <Menu align="right" label={width === 'desktop' ? 'Preview' : humanise(width)}>
      {(Object.keys(WIDTHS) as Width[]).map((w) => (
        <button key={w} type="button" role="menuitemradio" aria-checked={width === w} class="app-menu__item app-menu__action manage__item" onClick={() => setWidth(w)}>
          <span class="manage__tick">{width === w && <CheckIcon />}</span><span class="app-menu__label">{humanise(w)}</span>
        </button>
      ))}
      {(['light', 'dark'] as const).map((m) => (
        <button key={m} type="button" role="menuitemradio" aria-checked={shownMode === m} onClick={() => setMode(m)}
                class={`app-menu__item app-menu__action manage__item${m === 'light' ? ' manage__item--apart' : ''}`}>
          <span class="manage__tick">{shownMode === m && <CheckIcon />}</span><span class="app-menu__label">{humanise(m)} mode</span>
        </button>
      ))}
      <a class="app-menu__item manage__item manage__item--apart" role="menuitem" href={api.siteUrl(siteId ?? '', page.slug)} target="_blank" rel="noopener">
        <span class="manage__tick" /><span class="app-menu__label">Open in a new tab ↗</span>
      </a>
    </Menu>
  );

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
          <Outline sections={page.sections} components={byId} selected={selected} onSelect={choose}
                   onMove={(f, t) => void moveSection(f, t)}
                   onDropComponent={(c, at) => chooseLayout(c, at)}
                   onDuplicate={(id) => void duplicateSection(id)} onDelete={(id) => void deleteSection(id)} />
        )}
        <button type="button" class="btn btn--block btn--add" onClick={() => { setAdding(true); openDrawer(null); }}>＋ Add section</button>
      </div>
    ),
  };

  return (
    <>
    <AppBar page={pageMenu} status={status} tools={previewMenu} />
    <Workspace left={left}>
      <main class="content ed-main" aria-label="Preview">
        {choosing && choosingComponent && siteId && page && (
          <LayoutDialog siteId={siteId} pageId={page.id} component={choosingComponent} onClose={() => setChoosing(null)}
                        onPick={(variant) => { const c = choosing; setChoosing(null); void addSection(c.component, c.at, undefined, variant); }} />
        )}
        {error && <div class="editor__notice"><Notice tone="error">{error}</Notice></div>}
        <div class="preview-stage">
          {siteId && page && (
            <Preview siteId={siteId} pageId={page.id} sections={page.sections} selected={selected}
                     onSelect={choose} width={WIDTHS[width]} drawAt={DRAW_AT[width]} reloadKey={reloadKey + (dark?.version ?? 0)} mode={mode} />
          )}
        </div>
      </main>

      {(room || (popped && current)) && (
        <SidePop key={room ? 'docked' : 'over'} title={current ? (component?.name ?? current.component) : 'Section'}
                 onClose={room ? undefined : () => setPopped(false)}
                 actions={advanced && current && component && (
                   <button type="button" class="btn btn--small" onClick={() => void savePreset(current)}
                           title="Keep this section, as it is now, to add again from + Add section">Save to palette</button>)}>
          {component && component.placement !== 'main' && (
            <p class="hint everywhere">On every page: what you change here changes on all of them.</p>
          )}
          {current && component && context && (
            <SectionFields key={current.id} component={component} section={current} ctx={context}
                           onValues={(v) => setValues(current.id, v)}
                           onVariant={(v) => void setVariant(current.id, v)} />
          )}
          {current && !component && components.length > 0 && (
            <Notice tone="error">This section uses {current.component}, which isn't installed. You can delete it or leave it.</Notice>
          )}
          {page && !page.sections.length && <p class="muted">This page is empty. Add a section on the left to start.</p>}
        </SidePop>
      )}

      {adding && (
        <Modal title={`Add a section${chosen.current ? ' below the selected one' : ''}`} onClose={() => setAdding(false)}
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
                          onDesign={page.is_item_template || !advanced ? undefined : () => { setOpen(null); setDesigning(true); }}
                          onDelete={() => { setOpen(null); void deletePage(); }} />
          </div>
        </Modal>
      )}

    </Workspace>
    {pagesModal}
    </>
  );
}

/** How many pages the page's menu lists; the rest are behind All pages. */
const IN_MENU = 8;

/**
 * One section's fields, on the right. With room it's part of the screen, always there. Without
 * (`onClose` given) it's over the page, and Escape or ✕ closes it.
 */
function SidePop({ title, actions, onClose, children }: {
  title: string; actions?: ComponentChildren; onClose?: () => void; children: ComponentChildren;
}) {
  const box = useRef<HTMLElement>(null);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      // Escape closes it, unless a dialog opened from it (a picture picker, say) is on top.
      if (e.key === 'Escape' && onClose && !document.querySelector('dialog[open]')) onClose();
    };
    addEventListener('keydown', key);
    if (onClose) box.current?.querySelector<HTMLElement>('input, textarea, select, [contenteditable="true"]')?.focus({ preventScroll: true });
    // The page column gives up the room it takes, so all of the page stays in view (0.32).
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
    <section class={`side-pop${onClose ? '' : ' side-pop--docked'}`} role={onClose ? 'dialog' : 'region'} aria-label={`Section: ${title}`} ref={box}>
      <header class="side-pop__head">
        <h2>{title}</h2>
        {actions}
        {onClose && <button type="button" class="ui-modal__close side-pop__close" aria-label="Close" onClick={onClose}>✕</button>}
      </header>
      <div class="side-pop__body">{children}</div>
    </section>
  );
}
