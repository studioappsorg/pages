/**
 * The side panel's fields for one section, built from the component's field list. Every change
 * goes straight to `onValues`; the editor saves a moment later and the preview follows.
 */

import { useEffect, useState } from 'preact/hooks';
import { api, type Asset, type Component, type Field, type IconSets, type PageSummary, type Section, type Values, type ShopProduct } from '../api';
import { DarkVersion, type DarkImages } from '../media/DarkVersion';
import { MediaPicker } from '../media/Picker';
import { LayoutGrid } from './Layouts';
import { describe, humanise } from '../ui';

export interface FieldContext {
  siteId: string;
  /** Where the site's own addresses resolve in this app (/site/<id>), for thumbnails. */
  base: string;
  assets: Asset[];
  pages: PageSummary[];
  colors: string[];
  collections?: { id: string; name: string }[];
  /** The page being edited (for drawing layouts). */
  pageId?: string;
  /** The images' versions for dark mode (absent for people who can't change them). */
  dark?: DarkImages;
}

let idCounter = 0;
const nextId = () => `f${++idCounter}`;

function asString(v: unknown): string {
  return typeof v === 'string' ? v : v === undefined || v === null ? '' : String(v);
}

function defaultFor(field: Field): unknown {
  if (field.default !== undefined) return field.default;
  if (field.type === 'list' || field.type === 'gallery') return [];
  if (field.type === 'toggle') return false;
  if (field.type === 'select') return field.options?.[0] ?? '';
  return '';
}

export function SectionFields({ component, section, ctx, onValues, onVariant }: {
  component: Component;
  section: Section;
  ctx: FieldContext;
  onValues: (values: Values) => void;
  onVariant: (variant: string | null) => void;
}) {
  const [layouts, setLayouts] = useState(false);
  const variations = component.variations ?? [];
  const variation = variations.find((v) => v.id === section.variant) ?? variations[0];
  // The layout's fields: the type's (those it uses), then its own.
  const fields = [
    ...component.fields.filter((f) => !variation?.shows || variation.shows.includes(f.key)),
    ...(variation?.fields ?? []),
  ];
  return (
    <div class="fields">
      <FieldList fields={fields} values={section.values} ctx={ctx} onValues={onValues} />
      {fields.length === 0 && <p class="muted small">This section has nothing to fill in.</p>}
      {/* Words and pictures first (0.40); the other ways to lay them out are a click away. */}
      {variations.length > 1 && (
        <details class="change-layout" open={layouts} onToggle={(e) => setLayouts(e.currentTarget.open)}>
          <summary>Change layout <small class="muted">· {variation?.name ?? 'Standard'}, one of {variations.length}</small></summary>
          {layouts && (ctx.pageId ? (
            <LayoutGrid siteId={ctx.siteId} pageId={ctx.pageId} component={component} values={section.values}
                        current={section.variant} onPick={onVariant} />
          ) : (
            <select value={section.variant ?? ''} onChange={(e) => onVariant(e.currentTarget.value || null)}>
              {variations.map((v) => <option key={v.id} value={v.default ? '' : v.id}>{v.name}</option>)}
            </select>
          ))}
        </details>
      )}
    </div>
  );
}

function FieldList({ fields, values, ctx, onValues }: {
  fields: Field[]; values: Values; ctx: FieldContext; onValues: (values: Values) => void;
}) {
  return (
    <>
      {fields.map((field) => (
        <FieldInput key={field.key} field={field} ctx={ctx}
                    value={values[field.key] ?? defaultFor(field)}
                    onValue={(v) => onValues({ ...values, [field.key]: v })} />
      ))}
    </>
  );
}

function FieldInput({ field, value, onValue, ctx }: {
  field: Field; value: unknown; onValue: (value: unknown) => void; ctx: FieldContext;
}) {
  const [id] = useState(nextId);
  const label = field.label ?? humanise(field.key);
  const text = asString(value);

  switch (field.type) {
    case 'list':
      return <ListInput field={field} value={Array.isArray(value) ? (value as Values[]) : []} onValue={onValue} ctx={ctx} />;
    case 'api':
      return <ApiInput label={label} value={(value && typeof value === 'object' ? value : {}) as Record<string, string>}
                       onValue={onValue} ctx={ctx} help={field.help} />;
    case 'icon':
      return <IconInput id={id} label={label} value={text} onValue={onValue} help={field.help} />;
    case 'gallery':
      return <GalleryInput label={label} value={Array.isArray(value) ? value.map(asString) : []} onValue={onValue} ctx={ctx} />;
    case 'toggle':
      return (
        <label class="check">
          <input type="checkbox" checked={Boolean(value)} onChange={(e) => onValue(e.currentTarget.checked)} />
          <span>{label}</span>
        </label>
      );
    case 'select': {
      const options = field.options ?? [];
      const chosen = options.includes(text) ? text : String(field.default ?? options[0] ?? ''); // what the page shows
      if (options.length <= 3) {
        return (
          <div class="field">
            <span id={id}>{label}</span>
            <div class="segmented segmented--field" role="group" aria-labelledby={id}>
              {options.map((o) => (
                <button key={o} type="button" aria-pressed={chosen === o} onClick={() => onValue(o)}>{humanise(o)}</button>
              ))}
            </div>
          </div>
        );
      }
      return (
        <label class="field" for={id}>
          <span>{label}</span>
          <select id={id} value={chosen} onChange={(e) => onValue(e.currentTarget.value)}>
            {options.map((o) => <option key={o} value={o}>{humanise(o)}</option>)}
          </select>
        </label>
      );
    }
    case 'markdown':
      return <MarkdownField id={id} label={label} value={text} onValue={onValue} ctx={ctx} />;
    case 'richtext':
      return (
        <div class="field">
          <label for={id}>{label}</label>
          <textarea id={id} rows={7} value={text} aria-describedby={`${id}-hint`}
                    onInput={(e) => onValue(e.currentTarget.value)} />
          <small class="hint" id={`${id}-hint`}>
            Paragraphs, bold, italic, links and lists are kept.
          </small>
        </div>
      );
    case 'image':
      return <ImageInput id={id} label={label} value={text} onValue={onValue} ctx={ctx} help={field.help} />;
    case 'file':
    case 'video':
      return <FileInput id={id} label={label} value={text} onValue={onValue} ctx={ctx} kind={field.type} />;
    case 'tags':
      return (
        <div class="field">
          <label for={id}>{label}</label>
          <input id={id} value={Array.isArray(value) ? value.join(', ') : text} aria-describedby={`${id}-hint`}
                 onInput={(e) => onValue(e.currentTarget.value)} />
          <small class="hint" id={`${id}-hint`}>Separate tags with commas.</small>
        </div>
      );
    case 'collection':
      return (
        <label class="field" for={id}>
          <span>{label}</span>
          <select id={id} value={text} onChange={(e) => onValue(e.currentTarget.value)}>
            <option value="">{!ctx.collections?.length ? 'No collections yet' : field.key === 'posts' ? "The blog page's posts" : 'Choose a collection…'}</option>
            {(ctx.collections ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          {field.help && <small class="hint">{field.help}</small>}
        </label>
      );
    case 'link':
      return (
        <label class="field" for={id}>
          <span>{label}</span>
          <input id={id} value={text} list={`${id}-pages`} placeholder="/about, #section or https://…"
                 onInput={(e) => onValue(e.currentTarget.value)} />
          <datalist id={`${id}-pages`}>
            {ctx.pages.map((p) => <option key={p.id} value={p.slug}>{p.title}</option>)}
          </datalist>
        </label>
      );
    case 'number':
      return (
        <label class="field" for={id}>
          <span>{label}</span>
          <input id={id} type="number" value={text} onInput={(e) => onValue(e.currentTarget.valueAsNumber || 0)} />
        </label>
      );
    case 'date':
      return (
        <label class="field" for={id}>
          <span>{label}</span>
          <input id={id} type="date" value={text} onInput={(e) => onValue(e.currentTarget.value)} />
        </label>
      );
    case 'products':
      return <ProductsInput id={id} field={field} label={label} value={Array.isArray(value) ? value.map(asString) : []} onValue={onValue} ctx={ctx} />;
    case 'studioRef':
      return <StudioRefInput id={id} field={field} label={label} value={value} onValue={onValue} ctx={ctx} />;
    case 'color':
      return (
        <label class="field" for={id}>
          <span>{label}</span>
          <select id={id} value={text} onChange={(e) => onValue(e.currentTarget.value)}>
            <option value="">Theme default</option>
            {ctx.colors.map((c) => <option key={c} value={c}>{humanise(c)}</option>)}
          </select>
        </label>
      );
    default:
      return (
        <label class="field" for={id}>
          <span>{label}</span>
          {field.multiline ? (
            <textarea id={id} rows={3} value={text} onInput={(e) => onValue(e.currentTarget.value)} />
          ) : (
            <input id={id} value={text} onInput={(e) => onValue(e.currentTarget.value)} />
          )}
        </label>
      );
  }
}

interface Choice { id: string; label: string; note?: string; value: Values }

/** A form (Forms) or mailing list (Campaign), picked from what that app has. */
function StudioRefInput({ id, field, label, value, onValue, ctx }: {
  id: string; field: Field; label: string; value: unknown; onValue: (v: unknown) => void; ctx: FieldContext;
}) {
  const [choices, setChoices] = useState<Choice[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [round, setRound] = useState(0);
  const picked = (value && typeof value === 'object' ? value : {}) as Record<string, string>;
  const forms = field.app === 'forms';
  const app = forms ? 'Forms' : 'Campaign';

  useEffect(() => {
    setError(null);
    const load: Promise<Choice[]> = forms
      ? api.studioForms(ctx.siteId).then((all) => all.map((f) => ({ id: f.slug, label: f.title, value: { id: f.id, slug: f.slug, title: f.title } })))
      : api.studioLists(ctx.siteId).then((all) => all.map((l) => ({
          id: l.id, label: l.name, value: { id: l.id, name: l.name },
          note: l.signupOpen ? (l.doubleOptIn ? 'confirm by email' : undefined) : 'signup form is off in Campaign',
        })));
    load.then(setChoices, (e) => { setChoices([]); setError(describe(e)); });
  }, [ctx.siteId, forms, round]);

  const current = forms ? picked.slug ?? '' : picked.id ?? '';
  const known = choices?.some((c) => c.id === current);
  const chosen = choices?.find((c) => c.id === current);
  return (
    <div class="field">
      <label for={id}>{label}</label>
      <div class="studio-ref">
        <select id={id} value={current} disabled={choices === null} aria-describedby={`${id}-hint`}
                onChange={(e) => {
                  const c = choices?.find((x) => x.id === e.currentTarget.value);
                  onValue(c ? c.value : {});
                }}>
          <option value="">{choices === null ? 'Loading…' : choices.length ? `Choose ${forms ? 'a form' : 'a list'}…` : `No ${forms ? 'open forms' : 'lists'} in ${app}`}</option>
          {current && !known && <option value={current}>{picked.title || picked.name || current} (not found in {app})</option>}
          {(choices ?? []).map((c) => <option key={c.id} value={c.id}>{c.label}{c.note ? ` (${c.note})` : ''}</option>)}
        </select>
        <button type="button" class="btn btn--small" onClick={() => setRound((n) => n + 1)}>Refresh</button>
      </div>
      <small class="hint" id={`${id}-hint`}>
        {error ?? (chosen?.note === 'signup form is off in Campaign'
          ? 'Switch on this list\'s signup form in Campaign, or signups will be turned away.'
          : field.help ?? '')}
      </small>
    </div>
  );
}

/** Products from the connected Shop: one, or several in the order they're shown. None is all of them. */
function ProductsInput({ id, field, label, value, onValue, ctx }: {
  id: string; field: Field; label: string; value: string[]; onValue: (v: unknown) => void; ctx: FieldContext;
}) {
  const [all, setAll] = useState<ShopProduct[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api.shop(ctx.siteId).then((s) => setAll(s.list), (e) => { setAll([]); setError(describe(e)); }); }, [ctx.siteId]);
  const name = (x: string) => all?.find((p) => p.id === x)?.name ?? (all ? 'Not on sale now' : '…');
  const hint = <small class="hint" id={`${id}-hint`}>{error ?? field.help ?? ''}</small>;
  if (field.max === 1) {
    return (
      <div class="field">
        <label for={id}>{label}</label>
        <select id={id} value={value[0] ?? ''} disabled={!all} aria-describedby={`${id}-hint`} onChange={(e) => onValue(e.currentTarget.value ? [e.currentTarget.value] : [])}>
          <option value="">{all ? 'This page’s, or the first' : 'Loading…'}</option>
          {value[0] && !all?.some((p) => p.id === value[0]) && <option value={value[0]}>{name(value[0])}</option>}
          {all?.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.price})</option>)}
        </select>
        {hint}
      </div>
    );
  }
  const move = (n: number, by: number) => { const next = [...value]; const [x] = next.splice(n, 1); next.splice(n + by, 0, x!); onValue(next); };
  const left = all?.filter((p) => !value.includes(p.id)) ?? [];
  return (
    <div class="field">
      <label for={id}>{label}</label>
      {value.length > 0 && <ol class="picked-products">{value.map((x, n) => (
        <li key={x}><span>{name(x)}</span>
          <button type="button" class="icon-btn" aria-label={`Move ${name(x)} up`} disabled={n === 0} onClick={() => move(n, -1)}>↑</button>
          <button type="button" class="icon-btn" aria-label={`Move ${name(x)} down`} disabled={n === value.length - 1} onClick={() => move(n, 1)}>↓</button>
          <button type="button" class="icon-btn icon-btn--danger" aria-label={`Take out ${name(x)}`} onClick={() => onValue(value.filter((y) => y !== x))}>×</button></li>
      ))}</ol>}
      <select id={id} value="" disabled={!all || !left.length} aria-describedby={`${id}-hint`} onChange={(e) => { if (e.currentTarget.value) onValue([...value, e.currentTarget.value]); e.currentTarget.value = ''; }}>
        <option value="">{!all ? 'Loading…' : value.length ? 'Add another…' : `Everything on sale (${all.length}), or choose…`}</option>
        {left.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.price})</option>)}
      </select>
      {hint}
    </div>
  );
}

const API_PARTS: [string, string, string][] = [
  ['path', 'Path', '/positions'], ['query', 'Query', 'date={today}'], ['items', 'Where the list is', 'bodies'],
  ['title', 'Title', '{name}'], ['meta', 'Small print', '{degree}° {sign}'], ['text', 'Text', '{description}'],
  ['link', 'Link', '{url}'], ['image', 'Image', '{image_url}'], ['limit', 'Show at most', '12'],
];

/** What to ask one of the site's connections, and how to show each item of the answer. */
function ApiInput({ label, value, onValue, ctx, help }: {
  label: string; value: Record<string, string>; onValue: (v: unknown) => void; ctx: FieldContext; help?: string;
}) {
  const [names, setNames] = useState<string[] | null>(null);
  useEffect(() => { api.connections(ctx.siteId).then((r) => setNames(r.connections.map((c) => c.name)), () => setNames([])); }, [ctx.siteId]);
  const set = (key: string, v: string) => onValue({ ...value, [key]: v });
  return (
    <fieldset class="list-input api-input">
      <legend>{label}</legend>
      <label class="field"><span>Connection</span>
        <select value={value.connection ?? ''} onChange={(e) => set('connection', e.currentTarget.value)}>
          <option value="">Choose…</option>
          {(names ?? []).map((n) => <option key={n} value={n}>{n}</option>)}
        </select>
        {names && names.length === 0 && <small class="hint">Add one in Settings → Connections first.</small>}
      </label>
      {API_PARTS.map(([key, name, example]) => (
        <label key={key} class="field"><span>{name}</span>
          <input value={value[key] ?? ''} placeholder={example} onInput={(e) => set(key, e.currentTarget.value)} />
        </label>
      ))}
      <small class="hint">{help ? `${help} ` : ''}Write <code>{'{name}'}</code> for a value from each item (<code>{'{a.b}'}</code> for one inside),
        and <code>{'{today}'}</code> in the query for today's date. The list is a dotted path in the answer, like <code>data.items</code>.</small>
    </fieldset>
  );
}

let iconCache: Promise<IconSets> | null = null;
const ICONS_SHOWN = 240;

/** The SVG for an icon from the picker's sets (Lucide's line icons, or a brand logo). */
function iconSvg(sets: IconSets, name: string): string | null {
  const brand = sets.brands[name];
  if (brand) return `<svg viewBox="${brand[0]}" fill="currentColor" aria-hidden="true">${brand[1]}</svg>`;
  const shapes = sets.icons[name];
  return shapes ? `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${shapes}</svg>` : null;
}

/** A built-in icon (picked from the set) or a short symbol of your own. */
function IconInput({ id, label, value, onValue, help }: {
  id: string; label: string; value: string; onValue: (v: unknown) => void; help?: string;
}) {
  const [sets, setSets] = useState<IconSets | null>(null);
  const [open, setOpen] = useState(false);
  const [filter, setFilter] = useState('');
  const [kind, setKind] = useState<'icons' | 'brands'>(value.startsWith('brand-') ? 'brands' : 'icons');
  useEffect(() => {
    iconCache ??= api.icons();
    iconCache.then(setSets, () => { iconCache = null; });
  }, []);
  const svg = sets ? iconSvg(sets, value) : null;
  const words = filter.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const pool = sets ? Object.keys(kind === 'brands' ? sets.brands : sets.icons) : [];
  // Names first, then the icons whose search words match ("home" finds house).
  const byName = pool.filter((n) => words.every((w) => n.includes(w)));
  const named = new Set(byName);
  const byTag = words.length ? pool.filter((n) => !named.has(n) && words.every((w) => sets!.tags[n]?.includes(w))) : [];
  const found = [...byName, ...byTag];
  const title = (n: string) => sets?.labels[n] ?? n;
  return (
    <div class="field">
      <label for={id}>{label}</label>
      <div class="icon-input">
        <span class="icon-input__now" aria-hidden="true" dangerouslySetInnerHTML={svg ? { __html: svg } : undefined}>{svg ? null : value}</span>
        <input id={id} value={value} maxLength={40} placeholder="An icon's name, or a symbol like ◎"
               onInput={(e) => onValue(e.currentTarget.value)} />
        <button type="button" class="btn btn--small" aria-expanded={open} onClick={() => setOpen(!open)}>Icons…</button>
      </div>
      {help && <small class="hint">{help}</small>}
      {open && sets && (
        <div class="icon-picker">
          <div class="icon-picker__bar">
            <input type="search" aria-label="Find an icon" placeholder={kind === 'brands' ? 'Find a brand: facebook, whatsapp…' : 'Find an icon: home, phone, star…'}
                   value={filter} onInput={(e) => setFilter(e.currentTarget.value)} />
            <div class="segmented" role="group" aria-label="Which icons">
              <button type="button" aria-pressed={kind === 'icons'} onClick={() => setKind('icons')}>Icons</button>
              <button type="button" aria-pressed={kind === 'brands'} onClick={() => setKind('brands')}>Brand logos</button>
            </div>
          </div>
          <div class="icon-picker__grid" role="group" aria-label={kind === 'brands' ? 'Brand logos' : 'Icons'}>
            {found.slice(0, ICONS_SHOWN).map((n) => (
              <button key={n} type="button" class="icon-picker__item" title={title(n)} aria-label={title(n)} aria-pressed={n === value}
                      onClick={() => { onValue(n); setOpen(false); }} dangerouslySetInnerHTML={{ __html: iconSvg(sets, n)! }} />
            ))}
          </div>
          <small class="hint" role="status">
            {found.length === 0 ? 'No icons match.' : found.length > ICONS_SHOWN
              ? `Showing ${ICONS_SHOWN} of ${found.length}. Type to narrow them down.` : `${found.length} ${found.length === 1 ? 'icon' : 'icons'}.`}
            {kind === 'brands' ? ' Brand logos are from Font Awesome Free (CC BY 4.0).' : ' Icons are from Lucide.'}
          </small>
        </div>
      )}
    </div>
  );
}

function ImageInput({ id, label, value, onValue, ctx, help }: {
  id: string; label: string; value: string; onValue: (v: unknown) => void; ctx: FieldContext; help?: string;
}) {
  const [picking, setPicking] = useState(false);
  const templateImages = ctx.assets.filter((a) => a.image);
  const preview = /^https?:/.test(value) ? value : `${ctx.base}/${value.replace(/^\/+/, '')}`;
  return (
    <div class="field">
      <span>{label}</span>
      <div class="image-input">
        <button type="button" class="image-input__thumb" onClick={() => setPicking(true)} aria-label={`${label}: choose from Media`}>
          {value ? <img src={preview} alt="" /> : <span class="muted small">Choose</span>}
        </button>
        <div class="image-input__pick">
          <div class="actions">
            <button type="button" class="btn btn--small" onClick={() => setPicking(true)}>Choose…</button>
            {value && <button type="button" class="btn btn--small" onClick={() => onValue('')}>Remove</button>}
          </div>
          {templateImages.length > 0 && (
            <select aria-label={`${label}: the template's own images`}
                    value={templateImages.some((a) => a.path === value) ? value : ''}
                    onChange={(e) => e.currentTarget.value && onValue(e.currentTarget.value)}>
              <option value="">Template images…</option>
              {templateImages.map((a) => <option key={a.path} value={a.path}>{a.name}</option>)}
            </select>
          )}
          <input id={id} aria-label={`${label}: address`} value={value} placeholder="…or an https:// address"
                 onInput={(e) => onValue(e.currentTarget.value)} />
        </div>
      </div>
      {value && ctx.dark && <DarkVersion key={value} siteId={ctx.siteId} image={value} dark={ctx.dark} base={ctx.base} label={label} />}
      {help && <small class="hint">{help}</small>}
      {picking && (
        <MediaPicker siteId={ctx.siteId} current={value} onClose={() => setPicking(false)}
                     onPick={(item) => onValue(item.path)} />
      )}
    </div>
  );
}

function FileInput({ id, label, value, onValue, ctx, kind }: {
  id: string; label: string; value: string; onValue: (v: unknown) => void; ctx: FieldContext; kind: 'file' | 'video';
}) {
  const [picking, setPicking] = useState(false);
  const name = value ? value.split('/').pop() : '';
  return (
    <div class="field">
      <span id={`${id}-label`}>{label}</span>
      <div class="file-input">
        <span class={`library__file library__file--${kind === 'video' ? 'video' : 'file'} file-input__icon`} aria-hidden="true">
          {kind === 'video' ? '▶' : 'PDF'}
        </span>
        <span class="file-input__name">{name || <span class="muted">None chosen</span>}</span>
        <button type="button" class="btn btn--small" aria-describedby={`${id}-label`} onClick={() => setPicking(true)}>Choose…</button>
        {value && <button type="button" class="btn btn--small" onClick={() => onValue('')}>Remove</button>}
      </div>
      {picking && (
        <MediaPicker siteId={ctx.siteId} current={value} kind={kind} onClose={() => setPicking(false)}
                     onPick={(item) => onValue(item.path)} />
      )}
    </div>
  );
}

function GalleryInput({ label, value, onValue, ctx }: {
  label: string; value: string[]; onValue: (v: unknown) => void; ctx: FieldContext;
}) {
  return (
    <fieldset class="list-input">
      <legend>{label}</legend>
      {value.map((v, i) => (
        <div class="list-input__row" key={i}>
          <ImageInput id={`${label}-${i}`} label={`Image ${i + 1}`} value={v} ctx={ctx}
                      onValue={(nv) => onValue(value.map((x, j) => (j === i ? nv : x)))} />
          <button type="button" class="icon-btn" aria-label={`Remove image ${i + 1}`}
                  onClick={() => onValue(value.filter((_, j) => j !== i))}>✕</button>
        </div>
      ))}
      <button type="button" class="btn btn--small" onClick={() => onValue([...value, ''])}>Add image</button>
    </fieldset>
  );
}

/** "Questions" → "Question", "Buttons" → "Button": for "Add question" and item names. */
function singular(word: string): string {
  return word.endsWith('ies') ? `${word.slice(0, -3)}y` : word.replace(/s$/, '');
}

function itemTitle(field: Field, item: Values, index: number): string {
  for (const f of field.fields ?? []) {
    const v = item[f.key];
    if ((f.type === 'text' || f.type === 'markdown') && typeof v === 'string' && v.trim()) return v.trim().slice(0, 48);
  }
  return `${singular(field.label ?? humanise(field.key))} ${index + 1}`;
}

function ListInput({ field, value, onValue, ctx }: {
  field: Field; value: Values[]; onValue: (v: unknown) => void; ctx: FieldContext;
}) {
  const [open, setOpen] = useState<number | null>(value.length ? 0 : null);
  const label = field.label ?? humanise(field.key);
  const full = field.max !== undefined && value.length >= field.max;
  const blank = () => Object.fromEntries((field.fields ?? []).map((f) => [f.key, defaultFor(f)]));
  const move = (from: number, to: number) => {
    if (to < 0 || to >= value.length) return;
    const next = [...value];
    const [item] = next.splice(from, 1);
    next.splice(to, 0, item!);
    onValue(next);
    setOpen(to);
  };
  return (
    <fieldset class="list-input">
      <legend>{label}</legend>
      {value.map((item, i) => (
        <div class={`list-item${open === i ? ' is-open' : ''}`} key={i}>
          <div class="list-item__head">
            <button type="button" class="list-item__toggle" aria-expanded={open === i} onClick={() => setOpen(open === i ? null : i)}>
              <span aria-hidden="true">{open === i ? '▾' : '▸'}</span> {itemTitle(field, item, i)}
            </button>
            <button type="button" class="icon-btn" aria-label="Move up" disabled={i === 0} onClick={() => move(i, i - 1)}>↑</button>
            <button type="button" class="icon-btn" aria-label="Move down" disabled={i === value.length - 1} onClick={() => move(i, i + 1)}>↓</button>
            <button type="button" class="icon-btn" aria-label={`Remove ${itemTitle(field, item, i)}`}
                    onClick={() => { onValue(value.filter((_, j) => j !== i)); setOpen(null); }}>✕</button>
          </div>
          {open === i && (
            <div class="list-item__body">
              <FieldList fields={field.fields ?? []} values={item} ctx={ctx}
                         onValues={(nv) => onValue(value.map((x, j) => (j === i ? nv : x)))} />
            </div>
          )}
        </div>
      ))}
      <button type="button" class="btn btn--small" disabled={full}
              onClick={() => { onValue([...value, blank()]); setOpen(value.length); }}>
        Add {singular(label).toLowerCase()}
      </button>
      {full && <small class="hint">That's the most this section takes ({field.max}).</small>}
    </fieldset>
  );
}

/** Markdown fields open in the writing editor (loaded when first needed); a plain box until then. */
function MarkdownField({ id, label, value, onValue, ctx }: {
  id: string; label: string; value: string; onValue: (v: string) => void; ctx: FieldContext;
}) {
  const [mod, setMod] = useState<typeof import('./Writer') | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => { void import('./Writer').then(setMod, () => setFailed(true)); }, []);
  if (mod && ctx.siteId) return <mod.Writer id={id} label={label} value={value} onValue={onValue} siteId={ctx.siteId} base={ctx.base} />;
  return (
    <div class="field">
      <label for={id}>{label}</label>
      <textarea id={id} rows={7} value={value} disabled={!failed} onInput={(e) => onValue(e.currentTarget.value)} />
      {failed && <small class="hint">Markdown: **bold**, *italic*, [link](/page), ## heading, - list</small>}
    </div>
  );
}
