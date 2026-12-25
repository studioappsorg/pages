/**
 * Settings: the site's name and description, its brand (owners) with a live preview, its menu,
 * and the owner's own site values, usable as {{globals.<key>}} in any text.
 */

import { useAdvanced } from '../advanced';
import type { ComponentChildren } from 'preact';
import { Modal, PageHeader, Pages, Tabs, type Tab } from '@studioapps/ui';
import { useEffect, useRef, useState } from 'preact/hooks';
import { api, type DnsCheck, type DomainInfo, type Integration, type StudioApp, type Analytics, type CustomField, type Globals, type NavItem, type PageSummary, type Publishing, type Theme, type BrandAnswer, type BrandPreset, type BrandStyle, type ContrastProblem, type ShopState } from '../api';
import { MediaPicker } from '../media/Picker';
import { ConnectionsTab } from './Connections';
import { RedirectsTab } from './Redirects';
import { EmailTab } from './EmailSettings';
import { can, useCurrentSite } from '../site';
import { BrandPresets } from './BrandPresets';
import { FontPicker, fontCatalogue } from './FontPicker';
import { HooksTab } from './Hooks';
import { PeopleTab } from './People';
import { Visits } from './Visits';
import { PartList, type Part } from '../parts';
import { LiveFrame, type Live } from '../live-frame';
import { describe, humanise, Notice } from '../ui';

/**
 * Settings, one tab at a time, each at its own address (/settings/site, /settings/menu, …), so
 * nothing needs scrolling to find. Everyday tabs come first; the ones most sites never need are
 * at the end. The brand moved to Design (0.28).
 */
/** Settings tabs most sites never need: shown with advanced tools (0.40), or when a link opens one. */
const ADVANCED_SETTINGS = ['/settings/values', '/settings/apps', '/settings/connections', '/settings/redirects', '/settings/hooks'];

/** Settings tabs only the site's managers and owners see (the server refuses the rest too). */
export const MANAGER_SETTINGS = ['/settings/email', '/settings/apps', '/settings/connections', '/settings/hooks'];

export function Settings({ address }: { address: string }) {
  const { siteId, error, role } = useCurrentSite();
  const owner = can(role).manage; // the site's owners and managers (0.20)
  const advanced = useAdvanced();
  const [globals, setGlobals] = useState<Globals | null>(null);
  const [schema, setSchema] = useState<CustomField[]>([]);
  const [pages, setPages] = useState<PageSummary[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    if (!siteId) return;
    api.globals(siteId).then((g) => { setGlobals(g.globals); setSchema(g.schema); }, (e) => setLoadError(describe(e)));
    api.pages(siteId).then(setPages, () => setPages([]));
  }, [siteId]);

  // Editors see what they can change, and who works on the site; managers see everything.
  const all: Array<[string, string, boolean, () => ComponentChildren]> = [
    ['/settings/site', 'Site', true, () => globals && siteId && <SiteParts siteId={siteId} owner={owner} globals={globals} onSaved={setGlobals} />],
    ['/settings/menu', 'Menu', true, () => globals && siteId && <MenuTab siteId={siteId} globals={globals} pages={pages} onSaved={setGlobals} />],
    ['/settings/visits', 'Visits', true, () => <Visits />],
    ['/settings/people', 'People', true, () => siteId && <PeopleTab siteId={siteId} />],
    ['/settings/email', 'Email', owner, () => siteId && <EmailTab siteId={siteId} />],
    ['/settings/values', 'Site values', true, () => globals && siteId && (
      <ValuesTab siteId={siteId} globals={globals} schema={schema} owner={owner}
                 onSaved={(g, s) => { setGlobals(g); setSchema(s); }} />
    )],
    ['/settings/apps', 'Studio Apps', owner, () => siteId && <AppsTab siteId={siteId} />],
    ['/settings/connections', 'Connections', owner, () => siteId && <ConnectionsTab siteId={siteId} />],
    ['/settings/redirects', 'Redirects', true, () => siteId && <RedirectsTab siteId={siteId} />],
    ['/settings/hooks', 'Hooks', owner, () => siteId && <HooksTab siteId={siteId} />],
  ];
  const tabs: Tab[] = all
    .filter(([href, , shown]) => shown && (advanced || !ADVANCED_SETTINGS.includes(href)
      || (href === '/settings/values' && schema.length > 0) // the template's own, such as the footer's text
      || address.split('?')[0] === href))
    .map(([href, label, , render]) => [href, label, render]);
  return (
    <>
      <PageHeader title="Settings" intro={globals?.siteName ?? ''} />
      {(error || loadError) && <Notice tone="error">{error ?? loadError}</Notice>}
      <Tabs label="Settings" tabs={tabs} address={address} />
    </>
  );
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

/** The Site tab at a glance: name, publishing and domain, each opening in a pop-up (0.29). */
function SiteParts({ siteId, owner, globals, onSaved }: { siteId: string; owner: boolean; globals: Globals; onSaved: (g: Globals) => void }) {
  const [publishing, setPublishing] = useState<Publishing | null>(null);
  const [domain, setDomain] = useState<DomainInfo | null>(null);
  const load = () => {
    if (!owner) return;
    api.publishing(siteId).then(setPublishing, () => undefined);
    api.domain(siteId).then(setDomain, () => undefined);
  };
  useEffect(load, [siteId, owner]);
  const stats = publishing?.analytics.provider ?? 'none';
  const parts: Part[] = [
    {
      key: 'name', title: 'Name and description', summary: globals.siteName || 'No name yet',
      extra: globals.description || 'No description yet: search engines make their own',
      render: () => <SiteTab siteId={siteId} globals={globals} onSaved={onSaved} />,
    },
  ];
  if (owner) {
    parts.push({
      key: 'publishing', title: 'Address, sharing and statistics',
      summary: publishing?.url || <span class="brand-part__warn">No address yet</span>,
      extra: publishing && [
        publishing.shareImage ? 'Share image set' : 'No share image',
        stats === 'none' ? 'no statistics service' : `statistics by ${humanise(stats)}`,
        publishing.visitors.detailed ? 'detailed visits on' : 'detailed visits off',
      ].join(' · '),
      intro: 'Changes reach the live site the next time you publish.',
      render: () => <PublishingCard siteId={siteId} />,
    }, {
      key: 'domain', title: 'Domain', action: domain?.domain ? 'Change' : 'Set up',
      summary: domain?.domain || 'None yet',
      extra: domain?.domain ? (DOMAIN_STATE[domain.state] ?? '') : 'Use your own address, such as yourbusiness.com',
      render: () => <DomainCard siteId={siteId} />,
    });
  }
  return <PartList parts={parts} onClosed={load} />;
}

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

/** The menu as a plain list to work with: a link under another is a row marked `under`. */
type MenuRow = Omit<NavItem, 'items'> & { under?: boolean };

const toRows = (nav: NavItem[]): MenuRow[] =>
  nav.flatMap(({ items, ...top }) => [top, ...(items ?? []).map((i) => ({ ...i, under: true }))]);

function toMenu(rows: MenuRow[]): NavItem[] {
  const out: NavItem[] = [];
  for (const { under, ...item } of rows) {
    const parent = out[out.length - 1];
    if (under && parent) parent.items = [...(parent.items ?? []), item];
    else out.push(item);
  }
  return out;
}

/** The first row can't be under anything. */
const tidy = (rows: MenuRow[]) => rows.map((r, i) => (i === 0 && r.under ? { ...r, under: undefined } : r));

function MenuTab({ siteId, globals, pages, onSaved }: {
  siteId: string; globals: Globals; pages: PageSummary[]; onSaved: (g: Globals) => void;
}) {
  const [rows, setRows] = useState<MenuRow[]>(toRows(globals.nav ?? []));
  const [editing, setEditing] = useState<number | null>(null);
  const save = useSave();
  const opens = (i: number) => !rows[i]?.under && Boolean(rows[i + 1]?.under);
  const where = (item: MenuRow, i: number) => {
    if (!item.page && !item.link && opens(i)) return 'Opens the links under it';
    if (!item.page) return item.link || 'No address yet';
    const page = pages.find((p) => p.id === item.page);
    return page ? `${page.title} (${page.slug})` : 'A page that\'s gone';
  };
  const menu = toMenu(rows);
  const dirty = JSON.stringify(menu) !== JSON.stringify(toMenu(toRows(globals.nav ?? [])));
  const set = (i: number, item: MenuRow) => setRows(rows.map((x, j) => (j === i ? item : x)));
  const end = (i: number) => {
    let e = i + 1;
    while (!rows[i]?.under && rows[e]?.under) e += 1;
    return e;
  };
  /** One place up or down. A link with others under it takes them along, past a whole neighbour. */
  const move = (i: number, by: -1 | 1) => {
    const next = [...rows];
    const block = next.splice(i, end(i) - i);
    let to = i + by;
    if (!block[0]!.under) while (next[to]?.under) to += by;
    next.splice(to, 0, ...block);
    setRows(tidy(next));
  };
  const parentOf = (i: number) => {
    for (let j = i - 1; j >= 0; j -= 1) if (!rows[j]!.under) return rows[j]!;
    return undefined;
  };
  const remove = (i: number) => {
    const last = end(i);
    setRows(tidy(rows.map((r, j) => (j > i && j < last ? { ...r, under: undefined } : r)).filter((_, j) => j !== i)));
  };
  return (
    <div class="card form-card settings-card">
      <p class="muted">The links in the navigation bar, in order. Open a link to put it in a drop-down under the one above it.</p>
      {save.error && <Notice tone="error">{save.error}</Notice>}
      <Pages items={rows.map((item, i) => ({ item, i }))} row={48} head={0}>
        {(shown) => (
          <ol class="menu-rows">
            {shown.map(({ item, i }) => (
              <li key={i} class={`menu-row${item.under ? ' menu-row--under' : ''}`}>
                <button type="button" class="menu-row__open" onClick={() => setEditing(i)} aria-label={`Change ${item.label || 'this link'}`}>
                  <strong>{item.label || '(no label)'}</strong>
                  <span class="muted small">{where(item, i)}</span>
                  {item.style === 'button' && !item.under && <span class="badge">Button</span>}
                  {opens(i) && <span class="badge">Drop-down</span>}
                </button>
                <button type="button" class="icon-btn" aria-label={`Move ${item.label} up`} disabled={i === 0} onClick={() => move(i, -1)}>↑</button>
                <button type="button" class="icon-btn" aria-label={`Move ${item.label} down`} disabled={end(i) >= rows.length} onClick={() => move(i, 1)}>↓</button>
                <button type="button" class="icon-btn icon-btn--danger" aria-label={`Remove ${item.label}`} onClick={() => remove(i)}>✕</button>
              </li>
            ))}
          </ol>
        )}
      </Pages>
      {editing !== null && rows[editing] && (() => {
        const i = editing;
        const item = rows[i]!;
        const parent = parentOf(i);
        const { page: _page, link: _link, ...rest } = item;
        return (
          <Modal title={item.label || 'Menu link'} onClose={() => setEditing(null)} intro="Press Done, then Save to put it in the menu.">
            <div class="ui-modal__body form-card">
              <label class="field">
                <span>Label</span>
                <input value={item.label} maxLength={60} onInput={(e) => set(i, { ...item, label: e.currentTarget.value })} />
              </label>
              <label class="field">
                <span>Goes to</span>
                <select value={item.page ? `page:${item.page}` : opens(i) && item.link === undefined ? 'none' : 'link'}
                        onChange={(e) => {
                          const v = e.currentTarget.value;
                          set(i, v === 'none' ? rest : v === 'link' ? { ...rest, link: item.link ?? '' } : { ...rest, page: v.slice(5) });
                        }}>
                  {opens(i) && <option value="none">Nothing, it only opens its drop-down</option>}
                  {pages.map((p) => <option key={p.id} value={`page:${p.id}`}>{p.title} ({p.slug})</option>)}
                  <option value="link">Another address…</option>
                </select>
              </label>
              {!item.page && !(opens(i) && item.link === undefined) && (
                <label class="field">
                  <span>Address</span>
                  <input value={item.link ?? ''} placeholder="https://… or #section"
                         onInput={(e) => set(i, { ...item, link: e.currentTarget.value })} />
                </label>
              )}
              {parent && !opens(i) && (
                <label class="check">
                  <input type="checkbox" checked={Boolean(item.under)}
                         onChange={(e) => set(i, { ...item, under: e.currentTarget.checked || undefined })} />
                  <span>In a drop-down under {parent.label || 'the link above'}</span>
                </label>
              )}
              {!item.under && (
                <label class="check">
                  <input type="checkbox" checked={item.style === 'button'}
                         onChange={(e) => set(i, { ...item, style: e.currentTarget.checked ? 'button' : undefined })} />
                  <span>Show as a button</span>
                </label>
              )}
            </div>
            <div class="ui-modal__foot"><button type="button" class="btn btn--primary" onClick={() => setEditing(null)}>Done</button></div>
          </Modal>
        );
      })()}
      <button type="button" class="btn btn--small" disabled={menu.length >= 20}
              onClick={() => { setRows([...rows, { label: 'New link', page: pages[0]?.id }]); setEditing(rows.length); }}>Add a link</button>
      <SaveBar {...save} dirty={dirty}
               onSave={() => void save.run(async () => onSaved((await api.saveGlobals(siteId, { ...globals, nav: menu })).globals))} />
    </div>
  );
}

// --------------------------------------------------------------------------- brand

const CHOSEN: [string, string, string][] = [
  ['bg', 'Background', ''], ['text', 'Text', ''], ['accent', 'Accent', 'Buttons and links'],
  ['accent-2', 'Second accent', 'Optional'],
];
const FINE_TUNE: [string, string][] = [['muted', 'Quiet text'], ['surface', 'Panels'], ['border', 'Lines']];
const DARK_SHOWN = ['bg', 'text', 'accent', 'accent-2', 'muted'];
const COLOR_LABEL: Record<string, string> = Object.fromEntries([...CHOSEN.map(([k, l]) => [k, l]), ...FINE_TUNE]);
const STYLE_DEFAULT: BrandStyle = {
  headings: 'semibold', tracking: 'normal', labels: 'accent', cards: 'outlined', images: 'brand', icons: 'circle', feature: 'light', motion: 'none',
};
const STYLE_ROWS: [keyof BrandStyle, string, [string, string][], string?][] = [
  ['headings', 'Heading weight', [['regular', 'Regular'], ['semibold', 'Semibold'], ['bold', 'Bold'], ['heavy', 'Heavy']]],
  ['tracking', 'Heading spacing', [['normal', 'Normal'], ['tight', 'Tight'], ['tighter', 'Tighter']]],
  ['labels', 'Small labels above headings', [['accent', 'Accent'], ['second', 'Second accent'], ['muted', 'Muted'], ['off', 'Hidden']]],
  ['cards', 'Cards', [['outlined', 'Outlined'], ['filled', 'Filled'], ['plain', 'Plain']]],
  ['images', 'Picture corners', [['brand', 'As the brand'], ['square', 'Square'], ['soft', 'Soft'], ['rounded', 'Rounded']]],
  ['icons', 'Icons', [['circle', 'In a circle'], ['tinted', 'Tinted chip'], ['neutral', 'Plain chip'], ['plain', 'On their own']]],
  ['feature', 'Hero and call to action', [['light', 'Light'], ['dark', 'Dark']],
    "Dark gives them the brand's dark colours over a glow of its accent, in light and dark mode."],
];
const RADII = ['0px', '6px', '10px', '14px', '20px'];
const WIDTHS = ['960px', '1120px', '1160px', '1280px'];
const LOGOS: [keyof NonNullable<Theme['logo']>, string, string][] = [
  ['main', 'Logo', 'Shown in the menu and the footer instead of the site name'],
  ['dark', 'Logo on dark backgrounds', 'Optional. Used in dark mode'],
  ['mark', 'Small mark', 'Optional. A square version for the browser tab'],
];

type BrandPart = 'look' | 'logo' | 'colours' | 'dark' | 'type' | 'style' | 'visitors';

export function BrandTab({ siteId, pages }: { siteId: string; pages: PageSummary[] }) {
  const [saved, setSaved] = useState<Theme | null>(null);
  const [theme, setTheme] = useState<Theme | null>(null);
  const [answer, setAnswer] = useState<BrandAnswer | null>(null);
  const [mode, setMode] = useState<'light' | 'dark'>('light');
  const [fontBusy, setFontBusy] = useState<string | null>(null);
  const [presetId, setPresetId] = useState<string | null>(null);
  const [fontError, setFontError] = useState<string | null>(null);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [part, setPart] = useState<BrandPart | null>(null);
  const save = useSave();
  useEffect(() => {
    api.theme(siteId).then((a) => { setSaved(a.theme); setTheme(a.theme); setAnswer(a); }, () => undefined);
  }, [siteId]);
  // The colours worked out (dark made from light) and the contrast checks, as the brand is edited.
  useEffect(() => {
    if (!theme || !answer || JSON.stringify(theme) === JSON.stringify(answer.theme)) return;
    const timer = setTimeout(() => { api.checkTheme(siteId, theme).then(setAnswer, () => undefined); }, 200);
    return () => clearTimeout(timer);
  }, [siteId, theme]);
  if (!theme || !saved || !answer) return null;

  const dirty = JSON.stringify(theme) !== JSON.stringify(saved);
  const auto = (theme.darkMode ?? 'auto') === 'auto';
  const all = answer.colors;
  const update = (patch: Partial<Theme>) => setTheme({ ...theme, ...patch });
  const setLight = (role: string, value: string | null) => {
    const light = { ...theme.colors.light };
    if (value === null) delete light[role]; else light[role] = value;
    update({ colors: { ...theme.colors, light } });
  };
  const setDark = (role: string, value: string) =>
    update({ darkMode: 'custom', colors: { ...theme.colors, dark: { ...theme.colors.dark, [role]: value } } });
  const fix = (m: 'light' | 'dark', p: ContrastProblem) => (m === 'light' ? setLight(p.color, p.suggestion) : setDark(p.color, p.suggestion));
  // Choosing fonts: a Google font is downloaded into the site as it's chosen (so the preview shows
  // it), and Google fonts no longer used are dropped. Saving keeps what's chosen.
  const chooseFonts = async (fonts: Theme['fonts'], role: 'heading' | 'body' | 'both') => {
    setFontError(null);
    setFontBusy(role);
    try {
      const catalogue = await fontCatalogue();
      let files = theme.fontFiles ?? [];
      for (const family of new Set([fonts.heading, fonts.body])) {
        if (files.some((f) => f.family === family) || !catalogue.some((f) => f.family === family)) continue;
        files = [...files, ...(await api.addGoogleFont(siteId, family)).files];
      }
      const used = new Set([fonts.heading, fonts.body]);
      const kept = files.filter((f) => f.source !== 'google' || used.has(f.family));
      setTheme((t) => (t ? { ...t, fonts, fontFiles: kept } : t));
    } catch (e) {
      setFontError(describe(e));
      setTheme((t) => (t ? { ...t, fonts } : t));
    } finally {
      setFontBusy(null);
    }
  };
  const uploadFonts = async (list: FileList | null) => {
    setFontError(null);
    for (const file of Array.from(list ?? [])) {
      try {
        const added = await api.uploadFont(siteId, file);
        setTheme((t) => (t ? { ...t, fontFiles: [...(t.fontFiles ?? []).filter((f) => f.file !== added.file), added] } : t));
      } catch (e) {
        setFontError(`${file.name}: ${describe(e)}`);
      }
    }
  };
  const uploaded = (theme.fontFiles ?? []).filter((f) => f.source === 'upload');
  const usePreset = (preset: BrandPreset) => {
    setPresetId(preset.id);
    update({ colors: { light: { ...preset.colors }, dark: {} }, darkMode: 'auto', radius: preset.radius, buttons: preset.buttons, style: { ...preset.style }, reveal: false });
    void chooseFonts(preset.fonts, 'both');
  };
  const look: BrandStyle = { ...STYLE_DEFAULT, ...theme.style };
  const setLook = (change: Partial<BrandStyle>) => update({ style: { ...look, ...change } });
  const entrance = look.motion === 'none' && theme.reveal ? 'rise' : look.motion;
  const home = pages.find((p) => p.slug === '/') ?? pages[0];
  const problems = [...answer.contrast.light.map((p) => ['light', p] as const), ...answer.contrast.dark.map((p) => ['dark', p] as const)];

  const chips = (colors: Record<string, string>, roles: string[]) => (
    <span class="brand-chips">{roles.filter((r) => colors[r]).map((r) => <span key={r} class="swatch__chip" title={`${COLOR_LABEL[r]}: ${colors[r]}`} style={{ background: colors[r] }} />)}</span>
  );
  const choiceName = (key: keyof BrandStyle) => STYLE_ROWS.find(([k]) => k === key)?.[2].find(([v]) => v === look[key])?.[1] ?? '';
  const logos = LOGOS.filter(([role]) => theme.logo?.[role]).map(([, label]) => label);
  const preset = answer.presets.find((p) => p.id === presetId);
  const PARTS: Array<[BrandPart, string, ComponentChildren, ComponentChildren]> = [
    ['look', 'Ready-made look', preset ? preset.name : 'Your own colours, fonts and style', null],
    ['logo', 'Logo', logos.length ? logos.join(', ') : 'None yet: the site name shows instead', null],
    ['colours', 'Colours', chips(all.light, CHOSEN.map(([r]) => r)),
      problems.length ? <span class="brand-part__warn">{problems.length === 1 ? '1 pair is hard to read' : `${problems.length} pairs are hard to read`}</span> : <span class="brand-part__ok">✓ Every colour reads well</span>],
    ['dark', 'Dark mode', <>{auto ? 'Made for you' : 'Adjusted'} {chips(all.dark, DARK_SHOWN)}</>, null],
    ['type', 'Type and shape', `${theme.fonts.heading} and ${theme.fonts.body} · ${theme.radius === '0px' ? 'square' : theme.radius} corners · ${humanise(theme.buttons ?? 'rounded').toLowerCase()} buttons · ${humanise(theme.spacing).toLowerCase()}`, null],
    ['style', 'Style', `${choiceName('headings')} headings · ${choiceName('cards').toLowerCase()} cards · icons ${choiceName('icons').toLowerCase()} · ${choiceName('feature').toLowerCase()} hero`, null],
    ['visitors', 'Visitors', `${(theme.modeSwitch ?? true) ? 'Light and dark switch shown' : 'Follows each visitor\'s setting'} · sections ${entrance === 'none' ? 'stay still' : `${entrance}`}`, null],
  ];
  const PART_BODY: Record<BrandPart, () => ComponentChildren> = {
    look: () => <>
        <BrandPresets presets={answer.presets} currentId={presetId} onPick={(p) => { usePreset(p); setPart(null); }} />
      </>,
    logo: () => <>
        <div class="logo-grid">
          {LOGOS.map(([role, label, help]) => (
            <LogoInput key={role} siteId={siteId} label={label} help={help} value={theme.logo?.[role] ?? ''}
                       dark={role === 'dark'} disabled={role === 'dark' && !theme.logo?.main}
                       onValue={(v) => { const logo = { ...theme.logo }; if (v) logo[role] = v; else delete logo[role]; update({ logo }); }} />
          ))}
        </div>

      </>,
    colours: () => <>
        <div class="color-grid">
          {CHOSEN.map(([role, label, help]) => (
            <ColorInput key={role} label={label} help={help} value={theme.colors.light[role] ?? all.light[role]}
                        worked={!(role in theme.colors.light)} onValue={(v) => setLight(role, v)}
                        onReset={role === 'accent-2' && role in theme.colors.light ? () => setLight(role, null) : undefined} />
          ))}
        </div>
        <details class="brand__more">
          <summary>Fine-tune</summary>
          <p class="hint">Worked out from the colours above. Change one only if you need to.</p>
          <div class="color-grid">
            {FINE_TUNE.map(([role, label]) => (
              <ColorInput key={role} label={label} value={theme.colors.light[role] ?? all.light[role]} worked={!(role in theme.colors.light)}
                          onValue={(v) => setLight(role, v)} onReset={role in theme.colors.light ? () => setLight(role, null) : undefined} />
            ))}
          </div>
        </details>

        <div class="contrast" role="status">
          {problems.length === 0 ? (
            <p class="contrast__ok">✓ Every colour reads well in light and dark mode.</p>
          ) : problems.map(([m, p]) => (
            <div key={`${m}-${p.check}`} class="contrast__row">
              <span><strong>{p.check}</strong> ({m}): {p.ratio}:1, needs {p.needs}:1</span>
              <button type="button" class="btn btn--small" onClick={() => fix(m, p)}>
                <span class="swatch__chip swatch__chip--small" style={{ background: p.suggestion }} /> Use {p.suggestion}
              </button>
            </div>
          ))}
        </div>

      </>,
    dark: () => <>
        <div class="field">
          <div class="segmented segmented--field" role="group" aria-label="Dark mode colours">
            <button type="button" aria-pressed={auto} onClick={() => update({ darkMode: 'auto', colors: { ...theme.colors, dark: {} } })}>Made for you</button>
            <button type="button" aria-pressed={!auto} onClick={() => update({ darkMode: 'custom' })}>Adjust</button>
          </div>
          <small class="hint">{auto ? 'Made from your colours: the same hues, turned for a dark background, checked for contrast.'
                                    : 'Change any dark colour. The others are still made from your colours.'}</small>
        </div>
        {auto ? (
          <div class="swatches" aria-label="Dark mode colours">
            {DARK_SHOWN.map((role) => (
              <span key={role} class="swatch" title={`${COLOR_LABEL[role]}: ${all.dark[role]}`}>
                <span class="swatch__chip" style={{ background: all.dark[role] }} />
                <span class="small">{COLOR_LABEL[role]}</span>
              </span>
            ))}
          </div>
        ) : (
          <div class="color-grid">
            {DARK_SHOWN.map((role) => (
              <ColorInput key={role} label={COLOR_LABEL[role]} value={theme.colors.dark[role] ?? all.dark[role]}
                          worked={!(role in theme.colors.dark)} onValue={(v) => setDark(role, v)} />
            ))}
          </div>
        )}

        <div class="contrast" role="status">
          {problems.length === 0 ? (
            <p class="contrast__ok">✓ Every colour reads well in light and dark mode.</p>
          ) : problems.map(([m, p]) => (
            <div key={`${m}-${p.check}`} class="contrast__row">
              <span><strong>{p.check}</strong> ({m}): {p.ratio}:1, needs {p.needs}:1</span>
              <button type="button" class="btn btn--small" onClick={() => fix(m, p)}>
                <span class="swatch__chip swatch__chip--small" style={{ background: p.suggestion }} /> Use {p.suggestion}
              </button>
            </div>
          ))}
        </div>

      </>,
    type: () => <>
        <div class="form-grid">
          {(['heading', 'body'] as const).map((role) => (
            <FontPicker key={role} siteId={siteId} label={role === 'heading' ? 'Headings font' : 'Text font'} value={theme.fonts[role]}
                        files={theme.fontFiles ?? []} busy={fontBusy === role || fontBusy === 'both'}
                        onPick={(family) => void chooseFonts({ ...theme.fonts, [role]: family }, role)} />
          ))}
          <label class="field">
            <span>Corners</span>
            <select value={theme.radius} onChange={(e) => update({ radius: e.currentTarget.value })}>
              {[...new Set([theme.radius, ...RADII])].map((r) => <option key={r} value={r}>{r === '0px' ? 'Square' : r}</option>)}
            </select>
          </label>
          <label class="field">
            <span>Page width</span>
            <select value={theme.maxWidth} onChange={(e) => update({ maxWidth: e.currentTarget.value })}>
              {[...new Set([theme.maxWidth, ...WIDTHS])].map((w) => <option key={w} value={w}>{w}</option>)}
            </select>
          </label>
        </div>
        <div class="field">
          <span id="brand-buttons">Buttons</span>
          <div class="segmented segmented--field" role="group" aria-labelledby="brand-buttons">
            {(['rounded', 'pill', 'square'] as const).map((b) => (
              <button key={b} type="button" aria-pressed={(theme.buttons ?? 'rounded') === b} onClick={() => update({ buttons: b })}>{humanise(b)}</button>
            ))}
          </div>
        </div>
        <div class="field">
          <span id="theme-spacing">Spacing</span>
          <div class="segmented segmented--field" role="group" aria-labelledby="theme-spacing">
            {(['compact', 'comfortable', 'airy'] as const).map((s) => (
              <button key={s} type="button" aria-pressed={theme.spacing === s} onClick={() => update({ spacing: s })}>{humanise(s)}</button>
            ))}
          </div>
        </div>
        {fontError && <Notice tone="error">{fontError}</Notice>}
        <details class="brand__more" open={uploaded.length > 0}>
          <summary>Your own fonts</summary>
          <p class="hint">Upload your brand's typeface: WOFF2, WOFF, TTF or OTF (TTF and OTF are converted to WOFF2). Upload each weight and italic you have; only upload fonts your licence lets you use on a website. They then appear at the top of the font lists.</p>
          {uploaded.length > 0 && (
            <ul class="font-files">
              {uploaded.map((f) => (
                <li key={f.file}>
                  <span><strong>{f.family}</strong> <span class="muted small">{f.weight.includes(' ') ? `weights ${f.weight.replace(' ', '–')}` : `weight ${f.weight}`}{f.style === 'italic' ? ', italic' : ''}</span></span>
                  <button type="button" class="btn btn--small" disabled={(f.family === theme.fonts.heading || f.family === theme.fonts.body) && uploaded.filter((x) => x.family === f.family).length === 1}
                          title="A font in use can't be removed; choose another first"
                          onClick={() => update({ fontFiles: (theme.fontFiles ?? []).filter((x) => x.file !== f.file) })}>Remove</button>
                </li>
              ))}
            </ul>
          )}
          <label class="btn btn--small font-files__add">
            Upload fonts…
            <input type="file" class="visually-hidden" multiple accept=".woff2,.woff,.ttf,.otf,font/woff2,font/woff,font/ttf,font/otf"
                   onChange={(e) => { void uploadFonts(e.currentTarget.files); e.currentTarget.value = ''; }} />
          </label>
        </details>

      </>,
    style: () => <>
        <p class="hint">How every section draws its headings, labels, cards, pictures and icons.</p>
        {STYLE_ROWS.map(([key, label, choices, help]) => (
          <div class="field" key={key}>
            <span id={`brand-style-${key}`}>{label}</span>
            <div class="segmented segmented--field" role="group" aria-labelledby={`brand-style-${key}`}>
              {choices.map(([value, name]) => (
                <button key={value} type="button" aria-pressed={look[key] === value}
                        onClick={() => setLook({ [key]: value } as Partial<BrandStyle>)}>{name}</button>
              ))}
            </div>
            {help && <small class="hint">{help}</small>}
          </div>
        ))}

      </>,
    visitors: () => <>
        <label class="check">
          <input type="checkbox" checked={theme.modeSwitch ?? true} onChange={(e) => update({ modeSwitch: e.currentTarget.checked })} />
          <span>Show a light and dark switch in the menu. Without it, the site follows each visitor's own setting.</span>
        </label>
        <div class="field">
          <span id="brand-motion">Sections enter as visitors scroll to them</span>
          <div class="segmented segmented--field" role="group" aria-labelledby="brand-motion">
            {([['none', 'Still'], ['fade', 'Fade'], ['rise', 'Rise'], ['slide', 'Slide']] as const).map(([value, name]) => (
              <button key={value} type="button" aria-pressed={entrance === value} onClick={() => update({ style: { ...look, motion: value }, reveal: false })}>{name}</button>
            ))}
          </div>
          <small class="hint">Cards and lists come in one after another. Not for visitors who've asked their computer for less motion.</small>
        </div>

      </>,
  };

  // At first glance: each part of the brand in a line, with Change to open just that part. The
  // preview beside it shows every change at once; nothing is kept until Save brand (0.29).
  return (
    <div class="theme-editor theme-editor--fit">
      <div class="brand-summary">
        {save.error && <Notice tone="error">{save.error}</Notice>}
        {warnings.map((w) => <Notice key={w} tone="error">{w}</Notice>)}
        <ul class="brand-parts">
          {PARTS.map(([key, title, summary, extra]) => (
            <li key={key} class="brand-part">
              <div class="brand-part__text">
                <strong>{title}</strong>
                <span class="brand-part__summary">{summary}</span>
                {extra && <span class="brand-part__extra">{extra}</span>}
              </div>
              <button type="button" class="btn btn--small" onClick={() => setPart(key)}>{key === 'look' ? 'Choose' : 'Change'}</button>
            </li>
          ))}
        </ul>
        <div class="save-bar">
          <button type="button" class="btn btn--primary" disabled={save.busy || !dirty}
                  onClick={() => void save.run(async () => { const a = await api.saveTheme(siteId, theme); setSaved(a.theme); setTheme(a.theme); setAnswer(a); setWarnings(a.warnings ?? []); })}>
            {save.busy ? 'Saving…' : 'Save brand'}
          </button>
          <button type="button" class="btn" disabled={!dirty} onClick={() => setTheme(saved)}>Undo changes</button>
          <span class="muted small" role="status">{save.done ? 'Saved.' : ''}</span>
        </div>
      </div>
      <div class="brand-preview">
        <div class="segmented" role="group" aria-label="Preview in">
          <button type="button" aria-pressed={mode === 'light'} onClick={() => setMode('light')}>Light</button>
          <button type="button" aria-pressed={mode === 'dark'} onClick={() => setMode('dark')}>Dark</button>
        </div>
        {home && <ThemePreview siteId={siteId} pageId={home.id} theme={theme} mode={mode} />}
      </div>
      {part && (
        <Modal title={PARTS.find(([k]) => k === part)![1]} onClose={() => setPart(null)}
               intro="Changes show in the preview straight away. Press Save brand to keep them.">
          <div class={`ui-modal__body brand-modal brand-modal--${part}`}>{PART_BODY[part]()}</div>
          <div class="ui-modal__foot">
            <button type="button" class="btn btn--primary" onClick={() => setPart(null)}>Done</button>
          </div>
        </Modal>
      )}
    </div>
  );
}

function ColorInput({ label, help, value, worked, onValue, onReset }: {
  label: string; help?: string; value: string; worked: boolean; onValue: (v: string) => void; onReset?: () => void;
}) {
  return (
    <div class="color-field">
      <input type="color" aria-label={label} value={value} onInput={(e) => onValue(e.currentTarget.value)} />
      <span>
        <strong>{label}</strong>
        <code>{value}{worked ? ' · automatic' : ''}</code>
        {help && <small class="muted">{help}</small>}
      </span>
      {onReset && <button type="button" class="icon-btn" aria-label={`${label}: back to automatic`} onClick={onReset}>↺</button>}
    </div>
  );
}

function LogoInput({ siteId, label, help, value, dark, disabled, onValue }: {
  siteId: string; label: string; help: string; value: string; dark: boolean; disabled: boolean; onValue: (v: string) => void;
}) {
  const [picking, setPicking] = useState(false);
  return (
    <div class={`logo-input${disabled ? ' is-disabled' : ''}`}>
      <button type="button" class={`logo-input__thumb${dark ? ' logo-input__thumb--dark' : ''}`} disabled={disabled}
              aria-label={`${label}: choose from Media`} onClick={() => setPicking(true)}>
        {value ? <img src={`/site/${siteId}/${value}`} alt="" /> : <span class="muted small">Choose</span>}
      </button>
      <span class="logo-input__text">
        <strong>{label}</strong>
        <small class="muted">{disabled ? 'Choose the main logo first' : help}</small>
        {value && <button type="button" class="link-btn small" onClick={() => onValue('')}>Remove</button>}
      </span>
      {picking && <MediaPicker siteId={siteId} current={value} onClose={() => setPicking(false)} onPick={(item) => onValue(item.path)} />}
    </div>
  );
}

function ThemePreview({ siteId, pageId, theme, mode }: { siteId: string; pageId: string; theme: Theme; mode: 'light' | 'dark' }) {
  const live = useRef<Live>(null);
  useEffect(() => {
    let cancelled = false;
    const timer = setTimeout(() => {
      api.previewHtml(siteId, pageId, null, theme).then((html) => { if (!cancelled) live.current?.show(html, pageId); }, () => undefined);
    }, 150);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [siteId, pageId, theme]);
  const apply = () => {
    const doc = live.current?.doc;
    if (doc?.documentElement) doc.documentElement.dataset.theme = mode;
  };
  useEffect(apply, [mode]);
  return (
    <div class="theme-preview">
      <LiveFrame live={live} title="Brand preview" sandbox="allow-same-origin allow-scripts" onReady={apply} />
    </div>
  );
}

// --------------------------------------------------------------------------- site values

const TYPES: [CustomField['type'], string][] = [
  ['text', 'Text'], ['markdown', 'Formatted text'], ['link', 'Link'], ['image', 'Image address'], ['number', 'Number'], ['toggle', 'Yes / no'],
];

/** Opens the list of which values there are (the other keys open one value). */
const WHICH = '\u0000which';

function ValuesTab({ siteId, globals, schema, owner, onSaved }: {
  siteId: string; globals: Globals; schema: CustomField[]; owner: boolean; onSaved: (g: Globals, s: CustomField[]) => void;
}) {
  const [fields, setFields] = useState<CustomField[]>(schema);
  const [values, setValues] = useState<Globals>(globals);
  const [open, setOpen] = useState<string | null>(null);
  const save = useSave();
  const schemaDirty = JSON.stringify(fields) !== JSON.stringify(schema);
  const valuesDirty = JSON.stringify(values) !== JSON.stringify(globals);

  const setField = (i: number, f: CustomField) => setFields(fields.map((x, j) => (j === i ? f : x)));
  const keyFrom = (label: string) =>
    label.trim().toLowerCase().replace(/[^a-z0-9]+(.)?/g, (_, c: string | undefined) => (c ? c.toUpperCase() : '')).replace(/^[^a-z]+/, '') || 'value';

  const shown = (f: CustomField) => {
    const v = globals[f.key];
    if (f.type === 'toggle') return v ? 'On' : 'Off';
    const text = String(v ?? '').trim();
    return text ? text.replace(/\s+/g, ' ') : <span class="muted">Empty</span>;
  };
  const editing = schema.find((f) => f.key === open);
  return (
    <div class="values-tab">
      <div class="page-header people-head">
        <p class="muted small">
          Write <code>{'{{globals.key}}'}</code> in any text, such as <code>{'{{globals.phone}}'}</code>, and every page that uses it follows when it changes here.
        </p>
        {owner && <div class="page-header__actions"><button type="button" class="btn" onClick={() => setOpen(WHICH)}>Choose which values</button></div>}
      </div>
      {save.error && !open && <Notice tone="error">{save.error}</Notice>}
      {schema.length === 0 && <p class="muted small">No values yet.{owner ? ' Press Choose which values to add some.' : ''}</p>}
      {schema.length > 0 && (
        <Pages items={schema} row={48} head={0}>
          {(page) => (
            <ul class="row-list">
              {page.map((f) => (
                <li key={f.key}>
                  <button type="button" class="row-list__open" onClick={() => { setValues(globals); setOpen(f.key); }}>
                    <strong>{f.label}</strong>
                    <code class="muted small">{`{{globals.${f.key}}}`}</code>
                    <span class="row-list__value">{shown(f)}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Pages>
      )}
      {editing && (
        <Modal title={editing.label} intro={<>Used as <code>{`{{globals.${editing.key}}}`}</code></>} onClose={() => setOpen(null)}>
          <form class="ui-modal__form" onSubmit={(e) => {
            e.preventDefault();
            void save.run(async () => { const r = await api.saveGlobals(siteId, values); onSaved(r.globals, r.schema); setValues(r.globals); setOpen(null); });
          }}>
            <div class="ui-modal__body form-card">
              {save.error && <Notice tone="error">{save.error}</Notice>}
              {editing.type === 'toggle' ? (
                <label class="check">
                  <input type="checkbox" checked={Boolean(values[editing.key])} onChange={(e) => setValues({ ...values, [editing.key]: e.currentTarget.checked })} />
                  <span>On</span>
                </label>
              ) : editing.type === 'markdown' || editing.multiline ? (
                <textarea aria-label={editing.label} rows={6} value={String(values[editing.key] ?? '')} onInput={(e) => setValues({ ...values, [editing.key]: e.currentTarget.value })} />
              ) : (
                <input aria-label={editing.label} type={(editing.type === 'number' ? 'number' : 'text') as 'text'} value={String(values[editing.key] ?? '')}
                       onInput={(e) => setValues({ ...values, [editing.key]: e.currentTarget.value })} />
              )}
            </div>
            <div class="ui-modal__foot">
              <button type="submit" class="btn btn--primary" disabled={save.busy || !valuesDirty}>{save.busy ? 'Saving…' : 'Save'}</button>
              <button type="button" class="btn" onClick={() => setOpen(null)}>Cancel</button>
            </div>
          </form>
        </Modal>
      )}
      {open === WHICH && owner && (
        <Modal title="Which values" intro="The details you repeat across pages: a phone number, an app's address, a price." onClose={() => { setFields(schema); setOpen(null); }}>
          <div class="ui-modal__body form-card">
            {save.error && <Notice tone="error">{save.error}</Notice>}
          <Pages items={fields.map((f, i) => ({ f, i }))} row={78} head={0}>
            {(shown) => <>{shown.map(({ f, i }) => (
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
          ))}</>}
          </Pages>
          </div>
          <div class="ui-modal__foot">
            <button type="button" class="btn btn--primary" disabled={save.busy || !schemaDirty}
                    onClick={() => void save.run(async () => { const r = await api.saveSchema(siteId, fields); onSaved(r.globals, r.schema); setFields(r.schema); setOpen(null); })}>
              {save.busy ? 'Saving…' : 'Save'}
            </button>
            <button type="button" class="btn" onClick={() => setFields([...fields, { key: 'value', type: 'text', label: '' }])}>Add a value</button>
          </div>
        </Modal>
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
      <label class="check">
        <input type="checkbox" checked={value.visitors.detailed}
               onChange={(e) => setValue({ ...value, visitors: { ...value.visitors, detailed: e.currentTarget.checked } })} />
        <span>Detailed visits: ask visitors to accept a cookie, then record where they came from, the pages they open and how long they stay.</span>
      </label>
      {value.visitors.detailed && (
        <>
          <label class="field">
            <span>Privacy page</span>
            <input value={value.visitors.privacy} placeholder="/privacy/" spellcheck={false}
                   onInput={(e) => setValue({ ...value, visitors: { ...value.visitors, privacy: e.currentTarget.value } })} />
            <small class="hint">Linked from the cookie question. A page of this site (/privacy/) or a full https:// address.</small>
          </label>
          <details class="hint">
            <summary>What to say on your privacy page</summary>
            <p>
              "With your permission, this site sets a cookie (ps_vid) to recognise your visits for six months. It records the
              pages you open, how long you stay, the site you came from, your browser and device, and your approximate
              location worked out from your IP address. Your IP address is deleted after 30 days and everything else
              after 400 days. It's used only to understand how this site is used and is never shared or sold. You can
              change your answer at any time with the Cookie settings link."
            </p>
            <p>Add a link to <code>#cookie-settings</code> (in your footer, say) so visitors can change their answer.
              People whose browser sends Global Privacy Control are never asked and never recorded.</p>
          </details>
        </>
      )}
      <p class="hint">Changes reach the live site the next time you publish.</p>
      <SaveBar {...save} dirty={JSON.stringify(value) !== JSON.stringify(saved)}
               onSave={() => void save.run(async () => { const p = await api.savePublishing(siteId, value); setSaved(p); setValue(p); })} />
    </div>
  );
}

// --------------------------------------------------------------------------- Studio Apps

const APP_TEXT: Record<StudioApp, { what: string; placeholder: string }> = {
  forms: {
    what: 'Adds the Form section: any published Forms form, shown on your page and kept up to date as you change it in Forms.',
    placeholder: 'https://forms.example.com',
  },
  campaign: {
    what: 'Adds the Newsletter signup section: a signup form in your site\'s own style that adds people to a Campaign list.',
    placeholder: 'https://mail.example.com',
  },
  shop: {
    what: 'Puts your products on the site, with a cart. The checkout happens in Shop, in this site\'s own design. Adds a Shop page, a page for each product, and the Products, Product and Featured product sections.',
    placeholder: 'https://shop.example.com',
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
  const parts: Part[] = (Object.keys(APP_TEXT) as StudioApp[]).map((app) => {
    const a = apps[app];
    return {
      key: app, title: a.name, action: a.url ? 'Change' : 'Connect',
      summary: a.url ? <>{a.check ? <span class={a.check.ok ? 'brand-part__ok' : 'brand-part__warn'}>{a.check.ok ? '● ' : '▲ '}{a.check.message}</span> : a.url}</> : 'Not connected',
      extra: APP_TEXT[app].what,
      intro: 'API keys stay in Pages: never shown again, never exported with a template and never put in published pages.',
      render: () => <AppCard siteId={siteId} app={app} saved={apps[app]} onSaved={(next) => setApps((now) => (now ? { ...now, [app]: next } : now))} />,
    };
  });
  return <PartList parts={parts} />;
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
        <small class="hint" id={`${idBase}-key-hint`}>In {saved.name}, make an API key for this site. {app === 'shop' ? 'Tick “Can make changes”: it lets Shop learn this site’s design.' : 'Read access is enough.'}</small>
      </div>
      {check && (
        <p class={`app-status ${check.ok ? 'app-status--ok' : 'app-status--bad'}`} role="status">
          <span aria-hidden="true">{check.ok ? '●' : '▲'}</span> {check.message}
        </p>
      )}
      {app === 'shop' && saved.connected && check?.ok && <ShopPart siteId={siteId} fresh={saved.shop} />}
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

/** How the shop is on this site. */
function ShopPart({ siteId, fresh }: { siteId: string; fresh?: ShopState }) {
  const [shop, setShop] = useState<ShopState | null>(fresh ?? null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { if (fresh) setShop(fresh); else api.shop(siteId).then(setShop, (e) => setError(describe(e))); }, [siteId, fresh]);
  if (error) return <Notice tone="error">{error}</Notice>;
  if (!shop) return null;
  return (
    <>
      <p>{shop.products === 1 ? '1 product' : `${shop.products} products`} on sale. Changes in Shop reach the site by themselves.</p>
      <label class="check">
        <input type="checkbox" checked={shop.cart} onChange={(e) => { setError(null); api.saveShop(siteId, e.currentTarget.checked).then(setShop, (x) => setError(describe(x))); }} />
        <span>Show the cart in the navigation bar</span>
      </label>
      {shop.problem && <Notice tone="error">{shop.problem}</Notice>}
      {!shop.address ? <Notice>Set the site's address in Settings → Site, then press Check again. Until then the cart opens in Shop, in Shop's own design.</Notice>
        : <p class="hint">Publish the site to put the shop on it, and add the Shop page to the menu under Settings → Menu. The cart works on the published site, not in the preview.</p>}
    </>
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
