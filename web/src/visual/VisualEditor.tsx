/**
 * The visual editor: GrapesJS (core, BSD-3-Clause) on the page itself.
 *
 * - The canvas loads the site's own styles (base, theme, every section's), so what's on screen is
 *   what's published.
 * - Blocks are the site's sections. Ordinary ones arrive as HTML to edit freely; live ones (menu,
 *   footer, lists, forms) are placeholders the server draws, edited in the usual field panel.
 * - The style panel offers the theme's own colours, type sizes, fonts and spacing, so whatever is
 *   changed stays in step with Settings → Theme, light and dark.
 * - Every change is saved (debounced): the project, plus the HTML and CSS the server cleans.
 */

import grapesjs, { type Component as GComponent, type Editor as GEditor } from 'grapesjs';
import { useEffect, useMemo, useRef, useState } from 'preact/hooks';
import { api, type Component, type PageDetail, type Section, type Values } from '../api';
import { SectionFields, type FieldContext } from '../editor/Fields';
import { symbolFor } from '../editor/Palette';
import { BASE } from '../studio';
import { describe, Notice } from '../ui';
import { SECTORS } from './brandStyles';

type Panel = 'blocks' | 'layers';
type SidePanel = 'style' | 'settings';
type Device = 'Desktop' | 'Tablet' | 'Phone';

interface LiveSelection { cid: string; component: Component; section: Section }

function liveSection(model: GComponent, n: string): Section {
  const attrs = model.getAttributes() as Record<string, string>;
  let values: Values = {};
  try { values = JSON.parse(attrs['data-ps-values'] || '{}') as Values; } catch { values = {}; }
  return { id: n, component: attrs['data-ps-live'] ?? '', values, variant: attrs['data-ps-variant'] || null } as Section;
}

export function VisualEditor({ siteId, page, components, ctx, pageSwitcher, onExit, onConverted }: {
  siteId: string;
  page: PageDetail;
  components: Map<string, Component>;
  ctx: FieldContext;
  pageSwitcher?: preact.ComponentChildren;
  onExit: () => void;
  /** The page was built from sections and is now saved as a visual page. */
  onConverted?: () => void;
}) {
  const canvas = useRef<HTMLDivElement>(null);
  const blocksEl = useRef<HTMLDivElement>(null);
  const layersEl = useRef<HTMLDivElement>(null);
  const stylesEl = useRef<HTMLDivElement>(null);
  const selectorsEl = useRef<HTMLDivElement>(null);
  const traitsEl = useRef<HTMLDivElement>(null);
  const editorRef = useRef<GEditor | null>(null);
  const [panel, setPanel] = useState<Panel>('blocks');
  const [side, setSide] = useState<SidePanel>('style');
  const [device, setDevice] = useState<Device>('Desktop');
  const [live, setLive] = useState<LiveSelection | null>(null);
  const [hasSelection, setHasSelection] = useState(false);
  const [state, setState] = useState<'loading' | 'saved' | 'saving' | 'error'>('loading');
  const [error, setError] = useState<string | null>(null);
  const placement = useMemo(() => new Map([...components.values()].map((c) => [c.id, c.placement])), [components]);

  useEffect(() => {
    // GrapesJS's own panel styles, once.
    if (!document.querySelector('link[data-grapes]')) {
      const link = document.createElement('link');
      link.rel = 'stylesheet';
      link.href = `${BASE}/grapes.css`;
      link.dataset.grapes = '';
      document.head.appendChild(link);
    }
    let disposed = false;
    let timer = 0;
    const draws = new Map<string, number>();

    void Promise.all([api.design(siteId, page.id), api.blocks(siteId), api.media(siteId)]).then(([design, blocks, media]) => {
      if (disposed || !canvas.current) return;
      // Live blocks: placeholders drawn by the server, edited in the field panel. Registered as a
      // plugin, so the type exists before the page's components are read.
      const draw = (model: GComponent, el: HTMLElement) => {
        const section = liveSection(model, 'live');
        const key = model.getId();
        const ticket = (draws.get(key) ?? 0) + 1;
        draws.set(key, ticket);
        void api.drawLive(siteId, { component: section.component, values: section.values, variant: section.variant, page: page.id })
          .then((r) => { if (draws.get(key) === ticket) el.innerHTML = r.html; },
            () => { el.innerHTML = `<p style="padding:1rem;font:14px system-ui">${section.component} couldn't be drawn.</p>`; });
      };
      const livePlugin = (ed: GEditor) => {
        ed.DomComponents.addType('ps-live', {
          isComponent: (el: HTMLElement) => (el.tagName === 'DIV' && el.hasAttribute?.('data-ps-live')
            ? { type: 'ps-live', name: components.get(el.getAttribute('data-ps-live') ?? '')?.name ?? 'Live block' }
            : undefined),
          model: {
            defaults: { droppable: false, editable: false, stylable: false, traits: [], components: '' },
            init(this: GComponent) {
              const id = (this.getAttributes() as Record<string, string>)['data-ps-live'] ?? '';
              const where = placement.get(id);
              // The menu and footer belong at the top level of the page, not inside other blocks.
              if (where === 'header' || where === 'footer') this.set('draggable', '[data-gjs-type=wrapper]');
            },
          },
          view: {
            onRender(this: { el: HTMLElement; model: GComponent }) { draw(this.model, this.el); },
            init(this: { el: HTMLElement; model: GComponent; listenTo: (m: unknown, e: string, f: () => void) => void }) {
              this.listenTo(this.model, 'change:attributes', () => draw(this.model, this.el));
            },
          },
        });
      };
      const editor = grapesjs.init({
        plugins: [livePlugin],
        container: canvas.current,
        height: '100%',
        width: 'auto',
        storageManager: false,
        cssIcons: '',
        panels: { defaults: [] },
        protectedCss: '',
        avoidInlineStyle: true,
        blockManager: { appendTo: blocksEl.current! },
        layerManager: { appendTo: layersEl.current! },
        styleManager: { appendTo: stylesEl.current!, sectors: SECTORS as never },
        // Styles go on the element itself; class names are GrapesJS jargon this editor doesn't show.
        selectorManager: { appendTo: selectorsEl.current!, componentFirst: true },
        traitManager: { appendTo: traitsEl.current! },
        deviceManager: {
          devices: [
            { id: 'Desktop', name: 'Desktop', width: '' },
            { id: 'Tablet', name: 'Tablet', width: '820px', widthMedia: '992px' },
            { id: 'Phone', name: 'Phone', width: '390px', widthMedia: '480px' },
          ],
        },
        canvas: { styles: [`${BASE}/api/v1/sites/${encodeURIComponent(siteId)}/design.css`] },
        assetManager: {
          assets: media.filter((m) => m.kind === 'image').map((m) => ({ type: 'image', src: `${ctx.base}/${m.path}`, name: m.name })),
          upload: false,
          uploadFile: (e: DragEvent | Event) => {
            const files = (e as DragEvent).dataTransfer?.files ?? (e.target as HTMLInputElement).files;
            for (const file of Array.from(files ?? [])) {
              void api.upload(siteId, file).then((m) => editor.AssetManager.add({ type: 'image', src: `${ctx.base}/${m.path}`, name: m.name }),
                (err) => setError(describe(err)));
            }
          },
        },
        ...(design.visual && design.project ? { projectData: design.project } : { components: design.html }),
      });
      editorRef.current = editor;

      for (const b of blocks) {
        // A symbol for each block, as in + Add section and Campaign's blocks (0.33); a block for
        // one layout of a section shows the section's name, then the layout's under it.
        const component = components.get(b.id.split('#')[0]);
        const name = component?.name ?? b.label;
        const symbol = component ? symbolFor(component) : symbolFor({ id: b.id, name: b.label, icon: '' });
        const layout = b.label.startsWith(`${name}: `) ? b.label.slice(name.length + 2) : '';
        editor.Blocks.add(b.id, {
          label: `<span class="vb-icon" aria-hidden="true">${escapeHtml(symbol)}</span>`
            + `<span class="vb-label">${escapeHtml(layout ? name : b.label)}</span>`
            + (layout ? `<span class="vb-layout">${escapeHtml(layout)}</span>` : '')
            + (b.live ? '<span class="vb-live">Live</span>' : ''),
          attributes: { title: b.label },
          category: b.category,
          content: b.content,
        });
      }

      editor.on('component:selected', (model: GComponent) => {
        setHasSelection(true);
        if (model.get('type') === 'ps-live') {
          const section = liveSection(model, model.getId());
          const component = components.get(section.component);
          setLive(component ? { cid: model.getId(), component, section } : null);
          setSide('settings');
        } else {
          setLive(null);
        }
      });
      editor.on('component:deselected', () => { setHasSelection(Boolean(editor.getSelected())); setLive(null); });

      let converting = !design.visual;
      const save = () => {
        setState('saving');
        const html = editor.getHtml();
        const css = editor.getCss({ avoidProtected: true }) ?? '';
        api.saveDesign(siteId, page.id, { project: editor.getProjectData() as Record<string, unknown>, html, css })
          .then(() => {
            setState('saved');
            setError(null);
            if (converting) { converting = false; onConverted?.(); }
          }, (err) => { setState('error'); setError(describe(err)); });
      };
      editor.on('load', () => {
        setState('saved');
        // A sections page becomes visual as soon as it's opened here: save the starting design.
        if (!design.visual) save();
      });
      editor.on('update', () => { window.clearTimeout(timer); setState('saving'); timer = window.setTimeout(save, 800); });
    }, (err) => { setState('error'); setError(describe(err)); });

    return () => {
      disposed = true;
      window.clearTimeout(timer);
      editorRef.current?.destroy();
      editorRef.current = null;
    };
  }, [siteId, page.id]);

  useEffect(() => { editorRef.current?.setDevice(device); }, [device]);

  const setLiveValues = (values: Values) => {
    const editor = editorRef.current;
    if (!editor || !live) return;
    const model = editor.getSelected();
    if (!model || model.getId() !== live.cid) return;
    model.addAttributes({ 'data-ps-values': JSON.stringify(values) });
    setLive({ ...live, section: { ...live.section, values } });
  };
  const setLiveVariant = (variant: string | null) => {
    const model = editorRef.current?.getSelected();
    if (!model || !live) return;
    if (variant) model.addAttributes({ 'data-ps-variant': variant });
    else model.removeAttributes('data-ps-variant');
    setLive({ ...live, section: { ...live.section, variant } });
  };

  const stateLabel = { loading: 'Opening…', saved: 'All changes saved', saving: 'Saving…', error: 'Not saved' }[state];
  return (
    <div class="visual">
      <aside class="visual__left" aria-label="Blocks and layers">
        {pageSwitcher}
        <div class="tabs" role="tablist" aria-label="Show">
          <button type="button" role="tab" aria-selected={panel === 'blocks'} onClick={() => setPanel('blocks')}>Blocks</button>
          <button type="button" role="tab" aria-selected={panel === 'layers'} onClick={() => setPanel('layers')}>Layers</button>
        </div>
        <p class="muted small visual__hint">{panel === 'blocks' ? 'Drag a block onto the page.' : 'Everything on the page, in order. Drag to move.'}</p>
        <div class="visual__scroll" hidden={panel !== 'blocks'} ref={blocksEl} />
        <div class="visual__scroll" hidden={panel !== 'layers'} ref={layersEl} />
      </aside>

      <section class="visual__main" aria-label="Page">
        <div class="preview-bar">
          <div class="preview-bar__title">
            <h1>{page.title}</h1>
            <span class="muted small">{page.slug}</span>
            <span class={`save-state save-state--${state === 'error' ? 'error' : state === 'saved' ? 'saved' : 'saving'}`} role="status">{stateLabel}</span>
          </div>
          <div class="segmented" role="group" aria-label="Width">
            {(['Desktop', 'Tablet', 'Phone'] as Device[]).map((d) => (
              <button key={d} type="button" aria-pressed={device === d} onClick={() => setDevice(d)}>{d}</button>
            ))}
          </div>
          <div class="actions">
            <button type="button" class="btn btn--small" aria-label="Undo" title="Undo" onClick={() => editorRef.current?.UndoManager.undo()}>↶</button>
            <button type="button" class="btn btn--small" aria-label="Redo" title="Redo" onClick={() => editorRef.current?.UndoManager.redo()}>↷</button>
            <a class="btn" href={api.siteUrl(siteId, page.slug)} target="_blank" rel="noopener">Open ↗</a>
            <button type="button" class="btn" onClick={() => {
              if (!confirm('Go back to building this page from sections? The visual design is removed; the sections it had before come back.')) return;
              void api.removeDesign(siteId, page.id).then(onExit, (err) => setError(describe(err)));
            }}>Back to sections</button>
          </div>
        </div>
        {error && <div class="editor__notice"><Notice tone="error">{error}</Notice></div>}
        <div class="visual__canvas" ref={canvas} />
      </section>

      <aside class="visual__right" aria-label="Style and settings">
        <div class="tabs" role="tablist" aria-label="Show">
          <button type="button" role="tab" aria-selected={side === 'style'} onClick={() => setSide('style')}>Style</button>
          <button type="button" role="tab" aria-selected={side === 'settings'} onClick={() => setSide('settings')}>Settings</button>
        </div>
        <div class="visual__scroll">
          {!hasSelection && <p class="muted small visual__hint">Click something on the page to style it or change its settings. Double-click text to edit it.</p>}
          <div hidden={side !== 'style' || Boolean(live)}>
            <div ref={selectorsEl} />
            <div ref={stylesEl} />
          </div>
          {side === 'style' && live && <p class="muted small visual__hint">{live.component.name} follows the theme. Change its content under Settings.</p>}
          <div hidden={side !== 'settings' || Boolean(live)} ref={traitsEl} />
          {side === 'settings' && live && (
            <SectionFields key={live.cid} component={live.component} section={live.section} ctx={ctx}
                           onValues={setLiveValues} onVariant={setLiveVariant} />
          )}
        </div>
      </aside>
    </div>
  );
}

export default VisualEditor;

function escapeHtml(text: string): string {
  return text.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}
