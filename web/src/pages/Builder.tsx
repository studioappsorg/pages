/**
 * The section builder: GrapesJS (core, BSD-3-Clause) on one section at a time.
 *
 * - The canvas is the section in the site's brand. Styles come from the brand only (the same
 *   choices as the visual editor), so what's built follows the brand on every site, light and dark.
 * - Content is linked to the section type's fields: click a heading, choose *Heading* under
 *   Content. Lists repeat an element for each item; conditions show an element only when a field
 *   has a value. What isn't linked is fixed text.
 * - Elements (buttons, logo, menu, the light/dark switch, icons) are drawn by the app.
 * - Below the canvas, the section as it will be published, light and dark side by side, with
 *   anything that would stop it saving.
 * - Save to library puts it in Your sections: a new layout for the type (or a change to one of
 *   yours), ready for any page's layout picker and to export as a pack.
 */

import grapesjs, { type Component as GComponent, type Editor as GEditor } from 'grapesjs';
import { useEffect, useMemo, useRef, useState } from 'preact/hooks';
import {
  api, type BuilderDraft, type BuilderNewType, type BuilderOpened, type BuilderPreview, type Field, type Values,
} from '../api';
import { Thumb } from '../editor/Layouts';
import { navigate } from '../router';
import { useCurrentSite } from '../site';
import { BASE } from '../studio';
import { describe, Notice } from '../ui';
import { SECTORS } from '../visual/brandStyles';

type Device = 'Desktop' | 'Tablet' | 'Phone';
type Side = 'content' | 'style' | 'fields';

/** Shown on the canvas only: which parts are linked, repeated or shown sometimes. */
const HINTS = `
[data-psb-root] { min-height: 6rem; }
[data-psb-text] { box-shadow: inset 0 -2px 0 color-mix(in srgb, var(--ps-accent) 45%, transparent); }
[data-psb-if], [data-psb-unless] { outline: 1px dashed color-mix(in srgb, var(--ps-accent) 70%, transparent); outline-offset: 2px; }
[data-psb-each] { outline: 2px solid color-mix(in srgb, var(--ps-accent) 35%, transparent); outline-offset: 3px; }
ps-element { display: block; }
ps-element[name="icon"], ps-element[name="logo"], ps-element[name="mode"] { display: inline-block; }
ps-element * { pointer-events: none; }
[data-psb-root] :is(div, section, ul, ol, li, header, footer, article, figure):empty { min-height: 3rem; outline: 1px dashed color-mix(in srgb, var(--ps-text) 25%, transparent); outline-offset: -1px; }
img[src=""], img:not([src]) { min-width: 8rem; min-height: 5rem; background: var(--ps-surface); }
`;

const TEXT_TYPES = new Set(['text', 'richtext', 'markdown', 'number', 'date', 'select', 'color']);
const KINDS: { id: string; label: string; field: Partial<Field> }[] = [
  { id: 'text', label: 'Text', field: { type: 'text' } },
  { id: 'long', label: 'Longer text', field: { type: 'text', multiline: true } },
  { id: 'richtext', label: 'Rich text', field: { type: 'richtext' } },
  { id: 'image', label: 'Image', field: { type: 'image' } },
  { id: 'link', label: 'Link', field: { type: 'link' } },
  { id: 'icon', label: 'Icon', field: { type: 'icon' } },
  { id: 'toggle', label: 'On or off', field: { type: 'toggle' } },
  { id: 'list', label: 'List of items', field: { type: 'list', fields: [] } },
  { id: 'buttons', label: 'Buttons', field: { type: 'list', fields: [
    { key: 'label', type: 'text', label: 'Label' }, { key: 'link', type: 'link', label: 'Link' },
    { key: 'style', type: 'select', label: 'Style', options: ['primary', 'secondary'] },
  ] } },
];

function kindOf(f: Field): string {
  if (f.type === 'text') return f.multiline ? 'long' : 'text';
  if (f.type === 'list') return f.fields?.some((x) => x.key === 'label') && f.fields.some((x) => x.key === 'link') ? 'buttons' : 'list';
  return KINDS.some((k) => k.id === f.type) ? f.type : 'other';
}

function keyFrom(label: string, taken: Set<string>): string {
  const words = label.trim().replace(/[^A-Za-z0-9 ]+/g, ' ').split(/\s+/).filter(Boolean);
  let key = words.map((w, i) => (i ? w[0]!.toUpperCase() + w.slice(1).toLowerCase() : w.toLowerCase())).join('') || 'field';
  if (!/^[a-z_]/.test(key)) key = `f${key}`;
  let n = 2;
  const base = key;
  while (taken.has(key)) key = `${base}${n++}`;
  return key;
}

const escapeHtml = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

// --------------------------------------------------------------------------- what's in scope

interface Scope { lists: string[] }

/** The lists an element sits inside (outermost first): inside one, its items' fields are in reach. */
function scopeOf(model: GComponent | null | undefined): Scope {
  const lists: string[] = [];
  let p = model?.parent();
  while (p) {
    const each = (p.getAttributes() as Record<string, string>)['data-psb-each'];
    if (each) lists.unshift(each);
    p = p.parent();
  }
  return { lists };
}

interface Option { path: string; label: string; field: Field }

/** What each post in a collection offers a layout (a Posts or Collection list section). */
const POST_FIELDS: Field[] = [
  { key: 'title', type: 'text', label: 'Title' },
  { key: 'summary', type: 'text', label: 'Preview text', multiline: true },
  { key: 'cover', type: 'image', label: 'Image' },
  { key: 'date', type: 'text', label: 'Date' },
  { key: 'author', type: 'text', label: 'Author' },
  { key: 'category', type: 'text', label: 'Category' },
  { key: 'url', type: 'link', label: 'Link to the post' },
  { key: 'categoryUrl', type: 'link', label: 'Link to its category' },
];

/** What each product from Shop offers a layout. */
const PRODUCT_FIELDS: Field[] = [
  { key: 'title', type: 'text', label: 'Name' },
  { key: 'summary', type: 'text', label: 'One line about it', multiline: true },
  { key: 'picture', type: 'image', label: 'Picture' },
  { key: 'price', type: 'text', label: 'Price' },
  { key: 'label', type: 'text', label: 'Label' },
  { key: 'category', type: 'text', label: 'Category' },
  { key: 'url', type: 'link', label: 'Link to its page' },
];

/** A list field's item fields: its own, or a post's for a collection. */
function itemFields(f: Field | undefined): Field[] {
  if (!f) return [];
  return f.type === 'collection' ? POST_FIELDS : f.type === 'products' ? PRODUCT_FIELDS : f.fields ?? [];
}
const isList = (f: Field) => f.type === 'list' || f.type === 'collection' || f.type === 'products';

function optionsIn(fields: Field[], scope: Scope, want: (f: Field) => boolean): Option[] {
  const out: Option[] = [];
  let level: Field[] = fields;
  const levels: { fields: Field[]; name: string }[] = [{ fields, name: '' }];
  for (const key of scope.lists) {
    const list = level.find((f) => f.key === key && isList(f));
    level = itemFields(list);
    levels.push({ fields: level, name: list?.label ?? key });
  }
  const seen = new Set<string>();
  for (const { fields: fs, name } of levels.reverse()) {
    for (const f of fs) {
      if (!want(f) || seen.has(f.key)) continue;
      seen.add(f.key);
      out.push({ path: f.key, label: name ? `${f.label ?? f.key} (each ${name.toLowerCase()})` : f.label ?? f.key, field: f });
    }
  }
  return out;
}

function sample(values: Values, scope: Scope, path: string): unknown {
  const frames: unknown[] = [values];
  for (const key of scope.lists) {
    const list = lookup(frames, key);
    frames.push(Array.isArray(list) && list.length ? list[0] : {});
  }
  return lookup(frames, path);
}

function lookup(frames: unknown[], path: string): unknown {
  const [first, ...rest] = path.split('.');
  for (let i = frames.length - 1; i >= 0; i--) {
    const frame = frames[i];
    if (frame && typeof frame === 'object' && first! in (frame as object)) {
      let value: unknown = (frame as Record<string, unknown>)[first!];
      for (const part of rest) value = value && typeof value === 'object' ? (value as Record<string, unknown>)[part] : undefined;
      return value;
    }
  }
  return undefined;
}

function shownSample(field: Field | undefined, value: unknown, fallback: string): string {
  if (value === undefined || value === null || value === '' || typeof value === 'object') return escapeHtml(fallback);
  if (field && (field.type === 'richtext' || field.type === 'markdown')) return String(value);
  return escapeHtml(String(value));
}

// --------------------------------------------------------------------------- the screen

export function Builder() {
  const { siteId, error: siteError } = useCurrentSite();
  const params = new URLSearchParams(location.search);
  const want = { type: params.get('type'), layout: params.get('layout'), isNew: params.get('new') === '1' };
  const [newType, setNewType] = useState<BuilderNewType | null>(null);
  const [opened, setOpened] = useState<BuilderOpened | null>(null);
  const [problems, setProblems] = useState<string[] | null>(null);

  useEffect(() => {
    if (!siteId || (want.isNew && !newType)) return;
    setOpened(null);
    api.builderOpen(siteId, want.isNew ? { newType } : { type: want.type, layout: want.layout })
      .then((r) => ('ok' in r ? setOpened(r.ok) : setProblems(r.problems)), (e) => setProblems([describe(e)]));
  }, [siteId, want.type, want.layout, want.isNew, newType]);

  if (siteError) return <main class="content"><Notice tone="error">{siteError}</Notice></main>;
  if (want.isNew && !newType) return <NewTypeForm onStart={setNewType} />;
  if (problems) {
    return (
      <main class="content">
        <h1>Section builder</h1>
        <Notice tone="error">{problems.join(' ')}</Notice>
        <p><a href={`${BASE}/design/sections`} onClick={(e) => { e.preventDefault(); navigate('/design/sections'); }}>Back to Sections</a></p>
      </main>
    );
  }
  if (!siteId || !opened) return <main class="content"><p class="muted">Opening the section…</p></main>;
  return <BuilderCanvas key={`${opened.type.id}#${opened.layout.id ?? opened.layout.from}`} siteId={siteId} opened={opened} newType={newType} />;
}

function NewTypeForm({ onStart }: { onStart: (t: BuilderNewType) => void }) {
  const [name, setName] = useState('');
  const [fields, setFields] = useState<Field[]>([
    { key: 'heading', type: 'text', label: 'Heading' },
    { key: 'text', type: 'text', label: 'Text', multiline: true },
  ]);
  return (
    <main class="content">
      <header class="page-header">
        <div>
          <h1>A new section type</h1>
          <p class="muted">Name it and say what content it holds. You'll lay it out next, and can add fields later.</p>
        </div>
      </header>
      <form class="card builder-new" onSubmit={(e) => { e.preventDefault(); if (name.trim()) onStart({ name: name.trim(), fields }); }}>
        <label class="field"><span>Name</span>
          <input value={name} required maxLength={60} placeholder="Team, Pricing table, Testimonials…" onInput={(e) => setName(e.currentTarget.value)} />
        </label>
        <FieldsEditor fields={fields} onChange={setFields} />
        <div class="actions">
          <button type="button" class="btn" onClick={() => navigate('/design/sections')}>Cancel</button>
          <button type="submit" class="btn btn--primary">Lay it out</button>
        </div>
      </form>
    </main>
  );
}

// --------------------------------------------------------------------------- fields

export function FieldsEditor({ fields, onChange, nested }: { fields: Field[]; onChange: (f: Field[]) => void; nested?: boolean }) {
  const set = (i: number, f: Field) => onChange(fields.map((x, j) => (j === i ? f : x)));
  const add = () => {
    const taken = new Set(fields.map((f) => f.key));
    onChange([...fields, { key: keyFrom(nested ? 'name' : 'field', taken), type: 'text', label: '' }]);
  };
  return (
    <div class={`fields-editor${nested ? ' fields-editor--nested' : ''}`}>
      {fields.map((f, i) => {
        const kind = kindOf(f);
        return (
          <div key={i} class="fields-editor__row">
            <input aria-label="Field name" value={f.label ?? ''} placeholder="Name"
                   onInput={(e) => {
                     const label = e.currentTarget.value;
                     const taken = new Set(fields.filter((_, j) => j !== i).map((x) => x.key));
                     // A field keeps its key once it has content behind it; new ones follow their name.
                     set(i, { ...f, label, key: f.label ? f.key : keyFrom(label || 'field', taken) });
                   }} />
            <select aria-label="Kind" value={kind} disabled={kind === 'other'}
                    onChange={(e) => {
                      const k = KINDS.find((x) => x.id === e.currentTarget.value)!;
                      const { multiline: _m, fields: _f, options: _o, ...rest } = f;
                      set(i, { ...rest, ...k.field, key: f.key, label: f.label } as Field);
                    }}>
              {kind === 'other' && <option value="other">{f.type}</option>}
              {KINDS.filter((k) => !nested || !['list', 'buttons'].includes(k.id)).map((k) => <option key={k.id} value={k.id}>{k.label}</option>)}
            </select>
            <button type="button" class="icon-btn" aria-label={`Remove ${f.label || 'field'}`} onClick={() => onChange(fields.filter((_, j) => j !== i))}>✕</button>
            {kind === 'list' && (
              <div class="fields-editor__sub">
                <span class="muted small">Each item has</span>
                <FieldsEditor nested fields={f.fields ?? []} onChange={(sub) => set(i, { ...f, fields: sub })} />
              </div>
            )}
          </div>
        );
      })}
      <button type="button" class="link-btn small" onClick={add}>+ Add a field</button>
    </div>
  );
}

// --------------------------------------------------------------------------- canvas

interface Selected { cid: string; tag: string; attrs: Record<string, string>; scope: Scope; element: boolean; textual: boolean }

function BuilderCanvas({ siteId, opened, newType }: { siteId: string; opened: BuilderOpened; newType: BuilderNewType | null }) {
  const canvas = useRef<HTMLDivElement>(null);
  const blocksEl = useRef<HTMLDivElement>(null);
  const layersEl = useRef<HTMLDivElement>(null);
  const stylesEl = useRef<HTMLDivElement>(null);
  const editorRef = useRef<GEditor | null>(null);
  const [left, setLeft] = useState<'blocks' | 'layers'>('blocks');
  const [side, setSide] = useState<Side>('content');
  const [device, setDevice] = useState<Device>('Desktop');
  const [mode, setMode] = useState<'light' | 'dark'>('light');
  const [name, setName] = useState(opened.layout.name || 'Standard');
  const [typeFields, setTypeFields] = useState<Field[]>(opened.type.fields);
  const [layoutFields, setLayoutFields] = useState<Field[]>(opened.layout.fields);
  const [layoutId, setLayoutId] = useState<string | null>(opened.layout.id);
  const [typeId, setTypeId] = useState<string | null>(opened.type.id);
  const [selected, setSelected] = useState<Selected | null>(null);
  const [preview, setPreview] = useState<BuilderPreview | null>(null);
  const [showPreview, setShowPreview] = useState(true);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saveProblems, setSaveProblems] = useState<string[]>([]);
  const ownType = typeId === null || opened.type.own;
  const fields = useMemo(() => [...typeFields, ...layoutFields], [typeFields, layoutFields]);
  const fieldsRef = useRef(fields);
  fieldsRef.current = fields;
  const previewTimer = useRef(0);
  const [ready, setReady] = useState(false);

  const draft = (): BuilderDraft | null => {
    const editor = editorRef.current;
    const root = editor?.getWrapper()?.find('[data-psb-root]')[0];
    if (!editor || !root) return null;
    return {
      type: typeId, newType: typeId === null ? { name: newType?.name ?? opened.type.name, category: opened.type.category, fields: typeFields } : null,
      layoutId, name, html: root.components().map((c: GComponent) => c.toHTML()).join(''),
      css: editor.getCss({ avoidProtected: true }) ?? '', keptCss: opened.keptCss,
      fields: ownType ? [] : layoutFields,
    };
  };
  const draftRef = useRef(draft);
  draftRef.current = draft;
  const refreshPreview = () => {
    window.clearTimeout(previewTimer.current);
    previewTimer.current = window.setTimeout(() => {
      const d = draftRef.current();
      if (d) api.builderPreview(siteId, d).then(setPreview, (e) => setError(describe(e)));
    }, 600);
  };

  useEffect(() => {
    if (!document.querySelector('link[data-grapes]')) {
      const link = document.createElement('link');
      link.rel = 'stylesheet';
      link.href = `${BASE}/grapes.css`;
      link.dataset.grapes = '';
      document.head.appendChild(link);
    }
    const drawn = new Map<string, string>();
    const drawElement = (model: GComponent, el: HTMLElement) => {
      const attrs = model.getAttributes() as Record<string, string>;
      const scope = scopeOf(model);
      const frames: Values = { ...opened.values };
      for (const key of scope.lists) {
        const item = sample(opened.values, { lists: scope.lists.slice(0, scope.lists.indexOf(key)) }, key);
        if (Array.isArray(item) && item[0] && typeof item[0] === 'object') Object.assign(frames, item[0]);
      }
      const body = { name: attrs.name ?? '', value: attrs.value ?? null, literal: attrs.literal ?? null, values: frames };
      const key = JSON.stringify(body);
      const show = (html: string) => {
        el.innerHTML = html || `<span style="font:12px system-ui;opacity:.6">${escapeHtml(attrs.name ?? 'element')}</span>`;
      };
      if (drawn.has(key)) return show(drawn.get(key)!);
      void api.builderElement(siteId, body).then((r) => { drawn.set(key, r.html); show(r.html); }, () => show(''));
    };
    const types = (ed: GEditor) => {
      // Pictures come from the section's fields, not the media library.
      ed.DomComponents.addType('image', { model: { defaults: { activate: false, editable: false } } });
      // Text holds text: blocks go beside it, not inside (a linked one's content is replaced).
      ed.DomComponents.addType('text', { model: { defaults: { droppable: false } } });
      ed.DomComponents.addType('psb-root', {
        isComponent: (el: HTMLElement) => (el.nodeType === 1 && el.hasAttribute?.('data-psb-root') ? { type: 'psb-root' } : undefined),
        model: { defaults: { name: 'Section', removable: false, draggable: false, copyable: false, stylable: false, selectable: false, hoverable: false } },
      });
      ed.DomComponents.addType('psb-element', {
        isComponent: (el: HTMLElement) => (el.tagName === 'PS-ELEMENT'
          ? { type: 'psb-element', name: `Element: ${el.getAttribute('name')}`, components: [] } : undefined),
        model: { defaults: { tagName: 'ps-element', droppable: false, editable: false, stylable: false, traits: [] } },
        view: {
          onRender(this: { el: HTMLElement; model: GComponent }) { drawElement(this.model, this.el); },
          init(this: { el: HTMLElement; model: GComponent; listenTo: (m: unknown, e: string, f: () => void) => void }) {
            this.listenTo(this.model, 'change:attributes', () => drawElement(this.model, this.el));
          },
        },
      });
    };
    const editor = grapesjs.init({
      plugins: [types],
      container: canvas.current!,
      height: '100%',
      width: 'auto',
      storageManager: false,
      cssIcons: '',
      panels: { defaults: [] },
      protectedCss: HINTS,
      avoidInlineStyle: true,
      blockManager: { appendTo: blocksEl.current! },
      layerManager: { appendTo: layersEl.current! },
      styleManager: { appendTo: stylesEl.current!, sectors: SECTORS as never },
      selectorManager: { componentFirst: true },
      deviceManager: {
        devices: [
          { id: 'Desktop', name: 'Desktop', width: '' },
          { id: 'Tablet', name: 'Tablet', width: '820px', widthMedia: '992px' },
          { id: 'Phone', name: 'Phone', width: '390px', widthMedia: '480px' },
        ],
      },
      canvas: { styles: [`${BASE}/api/v1/sites/${encodeURIComponent(siteId)}/design.css`] },
      components: `<div data-psb-root class="${opened.rootClass}">${opened.html}</div>`,
      style: opened.css,
    });
    editorRef.current = editor;
    setReady(true);

    const linkedNotEditable = () => {
      editor.getWrapper()?.find('[data-psb-text]').forEach((c: GComponent) => c.set({ editable: false, droppable: false }));
    };
    const describeSelected = (model: GComponent | null | undefined) => {
      if (!model || model.get('type') === 'psb-root' || model.get('type') === 'wrapper') { setSelected(null); return; }
      const tag = String(model.get('tagName') ?? 'div').toLowerCase();
      setSelected({
        cid: model.getId(), tag, attrs: { ...(model.getAttributes() as Record<string, string>) }, scope: scopeOf(model),
        element: model.get('type') === 'psb-element',
        // Only something that holds text (not other elements) can show a field's text.
        textual: !['img', 'video', 'hr', 'br', 'ps-element'].includes(tag)
          && model.components().every((c: GComponent) => c.get('type') === 'textnode' || ['b', 'strong', 'em', 'i', 'span', 'br', 'a'].includes(String(c.get('tagName')).toLowerCase())),
      });
    };
    // Layers: only the inside of the section (its outer wrapper is fixed), and each element tied
    // to a field or a list says which, so content is easy to tell from structure.
    const badge = (model: GComponent) => {
      const a = model.getAttributes() as Record<string, string>;
      const tie = a['data-psb-each'] ? `list: ${a['data-psb-each']}` : a['data-psb-text'] ? a['data-psb-text']
        : a['data-psb-a-src'] ? a['data-psb-a-src'] : a['data-psb-a-href'] ? `link: ${a['data-psb-a-href']}`
          : a['data-psb-if'] ? `if ${a['data-psb-if']}` : a['data-psb-unless'] ? `unless ${a['data-psb-unless']}` : '';
      const auto = model.get('psbAutoName') as string | undefined;
      const own = model.get('name') as string | undefined;
      if (own && own !== auto) return; // renamed in the layers: keep it
      model.set({ name: undefined }, { silent: true });
      const label = tie ? `${model.getName()} ‹${tie}›` : undefined;
      model.set({ name: label, psbAutoName: label });
    };
    const badgeAll = () => editor.getWrapper()?.find('*').forEach(badge);
    editor.on('load', () => {
      linkedNotEditable();
      const root = editor.getWrapper()?.find('[data-psb-root]')[0];
      if (root) {
        editor.Layers.setRoot(root);
        // Open the first levels, so the section's parts show at once.
        [root, ...root.components().models, ...root.components().models.flatMap((c: GComponent) => c.components().models)]
          .forEach((c: GComponent) => editor.Layers.setOpen(c, true));
      }
      badgeAll();
      refreshPreview();
    });
    editor.on('component:add', badge);
    // Everything goes inside the section: the page around it isn't part of the layout.
    editor.on('block:drag:stop', (added: GComponent | undefined) => {
      const root = editor.getWrapper()?.find('[data-psb-root]')[0];
      if (!added || !root || added.parent() !== editor.getWrapper()) return;
      const host = root.components().at(0) ?? root;
      added.move(host, {});
      editor.select(added);
    });
    editor.on('component:selected', describeSelected);
    editor.on('component:deselected', () => describeSelected(editor.getSelected()));
    editor.on('component:update:attributes', (model: GComponent) => {
      badge(model);
      if (model === editor.getSelected()) describeSelected(model);
    });
    const onUpdate = () => { setDirty(true); refreshPreview(); };
    editor.on('update', onUpdate);
    return () => {
      window.clearTimeout(previewTimer.current);
      editor.UndoManager.stop();
      editor.off('update', onUpdate);
      // GrapesJS keeps a second, hidden copy of the content for reading styles; its debounced
      // clean-up would otherwise run after the editor is gone.
      const shallow = editor.Components.getShallowWrapper();
      editor.destroy();
      // Its pending timer calls components('') on it: make that do nothing now the editor is gone.
      if (shallow) (shallow as unknown as { components: () => unknown }).components = () => undefined;
      editorRef.current = null;
    };
  }, []);

  useEffect(() => { editorRef.current?.setDevice(device); }, [device]);
  useEffect(() => {
    const doc = editorRef.current?.Canvas.getDocument();
    if (doc) doc.documentElement.dataset.theme = mode;
  }, [mode]);

  // The blocks: fields of this type (already linked), elements, and plain parts.
  useEffect(() => {
    const editor = editorRef.current;
    if (!editor) return;
    for (const b of [...editor.Blocks.getAll()]) editor.Blocks.remove(b.getId());
    const v = opened.values;
    type Def = Record<string, unknown>;
    const fieldBlock = (f: Field, scope: Scope): Def | null => {
      const s = sample(v, scope, f.key);
      if (f.type === 'image') {
        return { type: 'image', attributes: { 'data-psb-a-src': f.key, 'data-psb-if': f.key, src: typeof s === 'string' ? s : '', alt: '' },
                 style: { width: '100%', height: 'auto', 'aspect-ratio': '4 / 3', 'object-fit': 'cover', 'border-radius': 'var(--ps-radius)' } };
      }
      if (f.type === 'link') return { tagName: 'a', attributes: { 'data-psb-a-href': f.key, href: '#' }, components: escapeHtml(f.label ?? 'Link') };
      if (f.type === 'icon') return { tagName: 'ps-element', attributes: { name: 'icon', value: f.key } };
      if (f.type === 'list' && kindOf(f) === 'buttons') return { tagName: 'ps-element', attributes: { name: 'buttons', value: f.key } };
      if (f.type === 'collection') {
        // A list of posts: each post's image, date and author, title, preview and Read more, with
        // paging handled for it (the page links are an element of their own).
        const inner = { lists: [...scope.lists, f.key] };
        const post = POST_FIELDS.filter((x) => ['cover', 'date', 'author', 'title', 'summary'].includes(x.key))
          .map((x) => fieldBlock(x, inner)).filter(Boolean) as Def[];
        const title = post.find((d) => (d.attributes as Record<string, string>)['data-psb-text'] === 'title');
        if (title) Object.assign(title, { tagName: 'h3', components: [{ tagName: 'a', attributes: { href: '#', 'data-psb-a-href': 'url', 'data-psb-text': 'title' }, editable: false, droppable: false, components: escapeHtml(String(sample(v, inner, 'title') ?? 'Title')) }], attributes: {} });
        if (fields.some((x) => x.key === 'readMore')) {
          post.push({ tagName: 'a', attributes: { class: 'ps-btn ps-btn--secondary', href: '#', 'data-psb-a-href': 'url', 'data-psb-text': 'readMore', 'data-psb-if': 'readMore' },
                      editable: false, droppable: false, components: 'Read more' });
        }
        const list: Def = {
          tagName: 'div', attributes: { 'data-page': '1', 'data-psb-t-data-ps-paging': `{{${f.key}Paging}}` },
          style: { display: 'grid', 'grid-template-columns': 'repeat(auto-fill, minmax(16rem, 1fr))', gap: 'var(--ps-space-m)' },
          components: [{ tagName: 'article', attributes: { 'data-psb-each': f.key }, style: { display: 'grid', gap: 'var(--ps-space-xs)', 'align-content': 'start' }, components: post }],
        };
        const pager = fields.some((x) => x.key === 'pager') ? [{ tagName: 'ps-element', attributes: { name: 'pager', value: 'pager' } }] : [];
        return { tagName: 'div', components: [list, ...pager] };
      }
      if (f.type === 'list') {
        const inner = (f.fields ?? []).map((x) => fieldBlock(x, { lists: [...scope.lists, f.key] })).filter(Boolean);
        return {
          tagName: 'ul', attributes: { role: 'list' },
          style: { 'list-style': 'none', padding: '0', margin: '0', display: 'grid', 'grid-template-columns': 'repeat(auto-fill, minmax(14rem, 1fr))', gap: 'var(--ps-space-m)' },
          components: [{ tagName: 'li', attributes: { 'data-psb-each': f.key }, style: { display: 'grid', gap: 'var(--ps-space-xs)', 'align-content': 'start' },
                         components: inner.length ? inner : '<p>Item</p>' }],
        };
      }
      if (!TEXT_TYPES.has(f.type)) return null;
      const tag = /^(heading|title)$/i.test(f.key) ? 'h2' : /^(name|label)$/i.test(f.key) ? 'h3' : f.type === 'richtext' || f.type === 'markdown' ? 'div' : 'p';
      return { tagName: tag, attributes: { 'data-psb-text': f.key }, editable: false, droppable: false, components: shownSample(f, s, f.label ?? f.key) };
    };
    for (const f of fields) {
      const content = fieldBlock(f, { lists: [] });
      if (content) editor.Blocks.add(`field-${f.key}`, { label: `<span class="vb-label">${escapeHtml(f.label ?? f.key)}</span>`, category: 'Fields', content: content as never });
    }
    const buttons = fields.find((f) => kindOf(f) === 'buttons');
    const elements: [string, string, string][] = [
      ...(buttons ? [['buttons', 'Buttons', `<ps-element name="buttons" value="${buttons.key}"></ps-element>`] as [string, string, string]] : []),
      ['logo', 'Logo', '<ps-element name="logo"></ps-element>'],
      ['menu', 'Menu', '<ps-element name="menu"></ps-element>'],
      ['mode', 'Light/dark switch', '<ps-element name="mode"></ps-element>'],
      ...(fields.some((f) => f.key === 'pager') ? [['pager', 'Page links', '<ps-element name="pager" value="pager"></ps-element>'] as [string, string, string]] : []),
      ['icon', 'Icon', `<ps-element name="icon" literal="star"></ps-element>`],
    ];
    for (const [id, label, content] of elements) editor.Blocks.add(`el-${id}`, { label: `<span class="vb-label">${label}</span>`, category: 'Elements', content });
    const space = 'var(--ps-space-m)';
    const basics: [string, string, unknown][] = [
      ['container', 'Container', '<div class="ps-container"></div>'],
      ['stack', 'Box', { tagName: 'div', style: { padding: space } }],
      ['card', 'Card', { tagName: 'div', style: { padding: space, 'background-color': 'var(--ps-surface)', 'border-radius': 'var(--ps-radius)' } }],
      ['cols2', 'Two columns', { tagName: 'div', style: { display: 'grid', 'grid-template-columns': '1fr 1fr', gap: space }, components: [{ tagName: 'div' }, { tagName: 'div' }] }],
      ['cols3', 'Three columns', { tagName: 'div', style: { display: 'grid', 'grid-template-columns': 'repeat(3, 1fr)', gap: space }, components: [{ tagName: 'div' }, { tagName: 'div' }, { tagName: 'div' }] }],
      ['heading', 'Heading', '<h2>A heading</h2>'],
      ['text', 'Text', '<p>Some words that stay the same everywhere.</p>'],
      ['eyebrow', 'Small line above', '<p class="ps-eyebrow">Small line above</p>'],
      ['divider', 'Line', '<hr>'],
    ];
    for (const [id, label, content] of basics) editor.Blocks.add(`basic-${id}`, { label: `<span class="vb-label">${label}</span>`, category: 'Parts', content: content as string });
  }, [fields, ready]);
  useEffect(() => { if (ready) refreshPreview(); }, [fields, ready]);

  // ---------------------------------------------------------------- content links

  const model = (): GComponent | null => {
    const m = editorRef.current?.getSelected();
    return m && selected && m.getId() === selected.cid ? m : null;
  };
  const setAttr = (name: string, value: string | null) => {
    const m = model();
    if (!m) return;
    if (value === null || value === '') m.removeAttributes(name);
    else m.addAttributes({ [name]: value });
  };
  const linkText = (path: string) => {
    const m = model();
    if (!m || !selected) return;
    if (!path) {
      setAttr('data-psb-text', null);
      m.set('editable', true);
      return;
    }
    const field = optionsIn(fields, selected.scope, () => true).find((o) => o.path === path)?.field;
    m.addAttributes({ 'data-psb-text': path });
    m.components(shownSample(field, sample(opened.values, selected.scope, path), field?.label ?? path));
    m.set({ editable: false, droppable: false });
  };
  const linkAttr = (attr: string, path: string) => {
    const m = model();
    if (!m || !selected) return;
    setAttr(`data-psb-a-${attr}`, path || null);
    if (path) {
      const value = sample(opened.values, selected.scope, path);
      m.addAttributes({ [attr]: typeof value === 'string' ? value : attr === 'href' ? '#' : '' });
    }
  };

  const save = async () => {
    const d = draft();
    if (!d) return;
    setSaving(true); setError(null); setMessage(null); setSaveProblems([]);
    try {
      if (typeId && opened.type.own && JSON.stringify(typeFields) !== JSON.stringify(opened.type.fields)) {
        await api.builderFields(siteId, typeId, typeFields);
      }
      const r = await api.builderSave(siteId, d);
      if ('problems' in r) { setSaveProblems(r.problems); return; }
      setTypeId(r.ok.type);
      setLayoutId(r.ok.layout);
      setDirty(false);
      history.replaceState(null, '', `${BASE}/builder?type=${encodeURIComponent(r.ok.type)}&layout=${encodeURIComponent(r.ok.layout)}`);
      setMessage(`Saved to Your sections. Choose “${name}” in the Layout picker of any ${opened.type.name || newType?.name} section.`);
    } catch (e) {
      setError(describe(e));
    } finally {
      setSaving(false);
    }
  };
  const remove = async () => {
    if (!typeId || !layoutId || !confirm(`Remove “${name}” from Your sections? Sections using it go back to the type's first layout.`)) return;
    try { await api.builderRemove(siteId, typeId, layoutId); setDirty(false); navigate('/design/sections'); } catch (e) { setError(describe(e)); }
  };
  const close = () => {
    if (dirty && !confirm('Leave the builder? Changes since you last saved are lost.')) return;
    navigate('/design/sections');
  };

  const s = selected;
  const textOptions = s ? optionsIn(fields, s.scope, (f) => TEXT_TYPES.has(f.type)) : [];
  const anyOptions = s ? optionsIn(fields, s.scope, () => true) : [];
  const listOptions = s ? optionsIn(fields, { lists: s.scope.lists }, isList) : [];
  const fixedAttrs = s ? Object.entries(s.attrs).filter(([k]) => k.startsWith('data-psb-t-')) : [];
  const stateLabel = saving ? 'Saving…' : dirty ? 'Not saved yet' : layoutId ? 'Saved' : 'New';

  return (
    <div class="visual builder">
      <aside class="visual__left" aria-label="Blocks and layers">
        <div class="tabs" role="tablist" aria-label="Show">
          <button type="button" role="tab" aria-selected={left === 'blocks'} onClick={() => setLeft('blocks')}>Blocks</button>
          <button type="button" role="tab" aria-selected={left === 'layers'} onClick={() => setLeft('layers')}>Layers</button>
        </div>
        <p class="muted small visual__hint">{left === 'blocks' ? 'Drag into the section. Fields come linked to their content.'
            : 'Everything in the section, in order. Drag to move or nest, double-click to rename, the eye hides one while you work. ‹Names› are the fields and lists an element shows.'}</p>
        <div class="visual__scroll" hidden={left !== 'blocks'} ref={blocksEl} />
        <div class="visual__scroll" hidden={left !== 'layers'} ref={layersEl} />
      </aside>

      <section class="visual__main builder__main" aria-label="Section">
        <div class="preview-bar">
          <div class="preview-bar__title builder__title">
            <span class="muted small">{opened.type.name || newType?.name}{!typeId && ' (new type)'} /</span>
            <input class="builder__name" aria-label="Layout name" value={name} maxLength={60}
                   onInput={(e) => { setName(e.currentTarget.value); setDirty(true); }} />
            <span class={`save-state save-state--${dirty ? 'saving' : 'saved'}`} role="status">{stateLabel}</span>
          </div>
          <div class="builder__views">
          <div class="segmented" role="group" aria-label="Width">
            {(['Desktop', 'Tablet', 'Phone'] as Device[]).map((d) => (
              <button key={d} type="button" aria-pressed={device === d} onClick={() => setDevice(d)}>{d}</button>
            ))}
          </div>
          <div class="segmented" role="group" aria-label="Canvas colours">
            {(['light', 'dark'] as const).map((m) => (
              <button key={m} type="button" aria-pressed={mode === m} onClick={() => setMode(m)}>{m === 'light' ? 'Light' : 'Dark'}</button>
            ))}
          </div>
          </div>
          <div class="actions">
            <button type="button" class="btn btn--small" aria-label="Undo" title="Undo" onClick={() => editorRef.current?.UndoManager.undo()}>↶</button>
            <button type="button" class="btn btn--small" aria-label="Redo" title="Redo" onClick={() => editorRef.current?.UndoManager.redo()}>↷</button>
            {layoutId && opened.layout.own && <button type="button" class="btn" onClick={() => void remove()}>Remove</button>}
            <button type="button" class="btn" onClick={close}>Close</button>
            <button type="button" class="btn btn--primary" disabled={saving} onClick={() => void save()}>
              {layoutId ? 'Save' : 'Save to library'}
            </button>
          </div>
        </div>
        {(error || message || saveProblems.length > 0) && (
          <div class="editor__notice">
            {error && <Notice tone="error">{error}</Notice>}
            {saveProblems.length > 0 && <Notice tone="error">{saveProblems.join(' ')}</Notice>}
            {message && <Notice tone="success">{message}</Notice>}
          </div>
        )}
        <div class="visual__canvas" ref={canvas} />
        <div class={`builder__preview${showPreview ? '' : ' builder__preview--closed'}`}>
          <button type="button" class="builder__preview-head" aria-expanded={showPreview} onClick={() => setShowPreview(!showPreview)}>
            <strong>As published</strong> <span class="muted small">light and dark{preview && preview.problems.length > 0 ? ` · ${preview.problems.length} to fix before saving` : ''}</span>
          </button>
          {showPreview && preview && (
            <div class="builder__preview-body">
              {preview.problems.length > 0 && <Notice tone="info">{preview.problems.join(' ')}</Notice>}
              <div class="builder__pair">
                {preview.light && <div><span class="muted small">Light</span><Thumb html={preview.light} title="Light" /></div>}
                {preview.dark && <div><span class="muted small">Dark</span><Thumb html={preview.dark} title="Dark" /></div>}
              </div>
            </div>
          )}
        </div>
      </section>

      <aside class="visual__right" aria-label="Content, style and fields">
        <div class="tabs" role="tablist" aria-label="Show">
          {(['content', 'style', 'fields'] as Side[]).map((t) => (
            <button key={t} type="button" role="tab" aria-selected={side === t} onClick={() => setSide(t)}>
              {t === 'content' ? 'Content' : t === 'style' ? 'Style' : 'Fields'}
            </button>
          ))}
        </div>
        <div class="visual__scroll">
          {side !== 'fields' && !s && <p class="muted small visual__hint">Click something in the section to link it to the section's content or style it.</p>}
          <div hidden={side !== 'style' || !s || s.element} ref={stylesEl} />
          {side === 'style' && s?.element && <p class="muted small visual__hint">Elements follow the brand on their own.</p>}
          {side === 'content' && s && (
            <div class="builder-content">
              <p class="small"><strong>{s.element ? `Element: ${s.attrs.name}` : `<${s.tag}>`}</strong>
                {s.scope.lists.length > 0 && <span class="muted"> · inside a repeated part</span>}</p>
              {s.element && s.attrs.name === 'buttons' && (
                <Pick label="Buttons from" value={s.attrs.value ?? ''} none="Choose a list"
                      options={optionsIn(fields, s.scope, (f) => kindOf(f) === 'buttons')} onPick={(p) => setAttr('value', p)} />
              )}
              {s.element && s.attrs.name === 'icon' && (
                <>
                  <Pick label="Icon from" value={s.attrs.value ?? ''} none="Always the same icon"
                        options={optionsIn(fields, s.scope, (f) => f.type === 'icon')}
                        onPick={(p) => { if (p) { setAttr('literal', null); setAttr('value', p); } else { setAttr('value', null); setAttr('literal', 'star'); } }} />
                  {!s.attrs.value && (
                    <label class="field"><span>Icon</span>
                      <input value={s.attrs.literal ?? ''} placeholder="star" onChange={(e) => setAttr('literal', e.currentTarget.value.trim().toLowerCase() || 'star')} />
                    </label>
                  )}
                </>
              )}
              {(s.tag === 'img' || s.tag === 'video') && (
                <>
                  <Pick label={s.tag === 'img' ? 'Picture from' : 'Video from'} value={s.attrs['data-psb-a-src'] ?? ''} none="Choose a field"
                        options={optionsIn(fields, s.scope, (f) => f.type === (s.tag === 'img' ? 'image' : 'video'))} onPick={(p) => linkAttr('src', p)} />
                  {s.tag === 'img' && (
                    <Pick label="Description from" value={s.attrs['data-psb-a-alt'] ?? ''} none="None (decorative)"
                          options={textOptions} onPick={(p) => linkAttr('alt', p)} />
                  )}
                </>
              )}
              {s.tag === 'a' && (
                <Pick label="Link to" value={s.attrs['data-psb-a-href'] ?? ''} none="Nowhere (fixed #)"
                      options={optionsIn(fields, s.scope, (f) => f.type === 'link')} onPick={(p) => linkAttr('href', p)} />
              )}
              {s.textual && !s.element && (
                <Pick label="Shows" value={s.attrs['data-psb-text'] ?? ''} none="Fixed text (double-click to edit)"
                      options={textOptions} onPick={linkText} />
              )}
              {!s.element && (
                <Pick label="Repeat for each" value={s.attrs['data-psb-each'] ?? ''} none="Don't repeat"
                      options={listOptions} onPick={(p) => setAttr('data-psb-each', p)} />
              )}
              <Pick label="Show only when this has content" value={(s.attrs['data-psb-if'] ?? '').split(' ')[0] ?? ''} none="Always"
                    options={anyOptions} onPick={(p) => setAttr('data-psb-if', p)} />
              <Pick label="Hide when this has content" value={(s.attrs['data-psb-unless'] ?? '').split(' ')[0] ?? ''} none="Never"
                    options={anyOptions} onPick={(p) => setAttr('data-psb-unless', p)} />
              {fixedAttrs.map(([k, v]) => (
                <p key={k} class="muted small">Its <code>{k.slice('data-psb-t-'.length)}</code> is set by the layout: <code>{v}</code></p>
              ))}
            </div>
          )}
          {side === 'fields' && (
            <div class="builder-fields">
              {ownType ? (
                <>
                  <p class="muted small">What a {opened.type.name || newType?.name} section holds. Changes apply to all its layouts when you save.</p>
                  <FieldsEditor fields={typeFields} onChange={(f) => { setTypeFields(f); setDirty(true); }} />
                </>
              ) : (
                <>
                  <p class="muted small">{opened.type.name} sections hold:</p>
                  <ul class="small builder-fields__list">
                    {typeFields.map((f) => <li key={f.key}>{f.label ?? f.key} <span class="muted">({kindOf(f) === 'other' ? f.type : KINDS.find((k) => k.id === kindOf(f))?.label})</span></li>)}
                  </ul>
                  <p class="muted small">This layout can add settings of its own:</p>
                  <FieldsEditor fields={layoutFields} onChange={(f) => { setLayoutFields(f); setDirty(true); }} />
                </>
              )}
            </div>
          )}
        </div>
      </aside>
    </div>
  );
}

function Pick({ label, value, none, options, onPick }: {
  label: string; value: string; none: string; options: Option[]; onPick: (path: string) => void;
}) {
  const known = !value || options.some((o) => o.path === value);
  return (
    <label class="field">
      <span>{label}</span>
      <select value={value} onChange={(e) => onPick(e.currentTarget.value)}>
        <option value="">{none}</option>
        {!known && <option value={value}>{value}</option>}
        {options.map((o) => <option key={o.path} value={o.path}>{o.label}</option>)}
      </select>
    </label>
  );
}

export default Builder;
