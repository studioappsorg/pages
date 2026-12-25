/**
 * The palette: the kinds of section to add, as big buttons with a symbol each, as in Campaign's
 * blocks and Forms' questions (0.31). One tab per group, so the pop-up never scrolls; Saved holds
 * sections kept with Save to palette. The last tab used comes back next time.
 */

import { useState } from 'preact/hooks';
import type { Component, Preset } from '../api';
import { usePref } from '../prefs';

const ORDER = ['Headers', 'Content', 'Layout', 'Actions', 'Collections', 'Footers', 'Studio Apps'];
const SAVED = 'Saved';

/** A symbol for each built-in section, in the same plain style as the other apps. */
const SYMBOL: Record<string, string> = {
  'core/hero': '▣', 'core/announcement': '!', 'core/nav': '▤', 'core/page-header': 'H', 'core/footer': '≡',
  'core/text': 'Aa', 'core/image': '▧', 'core/image-text': '▥', 'core/gallery': '▦', 'core/slider': '⇆',
  'core/quote': '❝', 'core/testimonials': '★', 'core/faq': '?', 'core/stats': '↗', 'core/team': '☺',
  'core/logos': '◎', 'core/tabs': '⊟', 'core/video': '▶', 'core/location': '⌖', 'core/code': '>_',
  'core/cards-grid': '⊞', 'core/columns': '‖', 'core/divider': '─', 'core/feature-list': '✓',
  'core/buttons': '▭', 'core/cta': '➜', 'core/contact-form': '✉', 'core/plan-cards': '$', 'core/price-list': '≔', 'core/social': '♡', 'core/search': '⌕',
  'core/post-list': '☷', 'core/collection-list': '☰', 'core/article': '¶', 'core/download-list': '⇩', 'core/api-list': '⇄',
  'studio/form': '✎', 'studio/signup': '@',
  'core/shop-products': '⊞', 'core/shop-product': '◈', 'core/shop-featured': '★',
};

/** For sections from packs, by the icon name they give (Lucide's names). */
const BY_ICON: Record<string, string> = {
  'layout-top': '▣', 'menu': '▤', 'heading': 'H', 'layout-bottom': '≡', 'text': 'Aa', 'image': '▧', 'images': '▦',
  'layout-split': '▥', 'gallery-horizontal': '⇆', 'quote': '❝', 'message-square-quote': '★', 'help': '?',
  'chart-column': '↗', 'users': '☺', 'panels-top-left': '⊟', 'terminal': '>_', 'grid': '⊞', 'columns': '‖',
  'minus': '─', 'list': '☰', 'cursor': '▭', 'megaphone': '➜', 'mail': '✉', 'search': '⌕', 'file-text': '¶',
  'download': '⇩', 'plug': '⇄', 'form': '✎', 'star': '★', 'video': '▶', 'map': '⌖', 'calendar': '▦', 'clock': '◷',
};

export function symbolFor(c: Pick<Component, 'id' | 'name' | 'icon'>): string {
  return SYMBOL[c.id] ?? BY_ICON[c.icon] ?? (c.name.trim()[0] ?? '▢').toUpperCase();
}

const isText = (v: unknown): v is string => typeof v === 'string';

export function Palette({ components, onAdd, presets = [], onAddPreset, onDeletePreset }: {
  components: Component[];
  onAdd: (id: string) => void;
  presets?: Preset[];
  onAddPreset?: (preset: Preset) => void;
  onDeletePreset?: (preset: Preset) => void;
}) {
  const groups = new Map<string, Component[]>();
  for (const c of components.filter((x) => x.available !== false)) groups.set(c.category, [...(groups.get(c.category) ?? []), c]);
  const rank = (name: string) => (ORDER.includes(name) ? ORDER.indexOf(name) : ORDER.length);
  const names = [...groups.keys()].sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
  if (presets.length) names.push(SAVED);
  const [remembered, setRemembered] = usePref<string>('palette-tab', 'Content', isText);
  const [tab, setTab] = useState(names.includes(remembered) ? remembered : names[0] ?? SAVED);
  const choose = (name: string) => { setTab(name); setRemembered(name); };
  return (
    <div class="palette palette--tiles">
      <div class="ui-tabs palette__tabs" role="tablist" aria-label="Kinds of section">
        {names.map((name) => (
          <button key={name} type="button" role="tab" id={`palette-tab-${name}`} aria-selected={tab === name}
                  class={`ui-tab${tab === name ? ' is-active' : ''}`} onClick={() => choose(name)}>
            {name}
            <span class="palette__count">{name === SAVED ? presets.length : groups.get(name)?.length}</span>
          </button>
        ))}
      </div>
      <div class="palette__panel" role="tabpanel" aria-labelledby={`palette-tab-${tab}`}>
        {tab === SAVED ? (
          <div class="blocks__grid">
            {presets.map((p) => (
              <span key={p.id} class="block-tile block-tile--saved">
                <button type="button" class="block-tile__add" onClick={() => onAddPreset?.(p)} title={`Add ${p.name}`}>
                  <span class="block-tile__icon" aria-hidden="true">{SYMBOL[p.component] ?? '★'}</span>
                  <span>{p.name}</span>
                </button>
                <button type="button" class="icon-btn block-tile__remove" aria-label={`Remove ${p.name} from the palette`}
                        onClick={() => onDeletePreset?.(p)}>✕</button>
              </span>
            ))}
          </div>
        ) : (
          <div class="blocks__grid">
            {(groups.get(tab) ?? []).map((c) => (
              <button key={c.id} type="button" class="block-tile" onClick={() => onAdd(c.id)}
                      title={`Add ${c.name}${c.variations.length > 1 ? `: ${c.variations.length} layouts to choose from` : ''}`}>
                <span class="block-tile__icon" aria-hidden="true">{symbolFor(c)}</span>
                <span>{c.name}</span>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
