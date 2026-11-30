/** The component palette: click to add after the selected section, or drag into the outline. */

import type { Component, Preset } from '../api';
import { DRAG_COMPONENT } from './Outline';

const ORDER = ['Headers', 'Content', 'Layout', 'Actions', 'Footers'];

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
  return (
    <div class="palette">
      {presets.length > 0 && (
        <section class="palette__group">
          <h3 class="panel-title">Saved</h3>
          <div class="palette__items">
            {presets.map((p) => (
              <span key={p.id} class="palette__saved">
                <button type="button" class="palette__item palette__item--saved" title={`Add ${p.name}`}
                        onClick={() => onAddPreset?.(p)}>{p.name}</button>
                <button type="button" class="icon-btn" aria-label={`Remove ${p.name} from the palette`}
                        onClick={() => onDeletePreset?.(p)}>✕</button>
              </span>
            ))}
          </div>
        </section>
      )}
      {names.map((name) => (
        <section key={name} class="palette__group">
          <h3 class="panel-title">{name}</h3>
          <div class="palette__items">
            {groups.get(name)!.map((c) => (
              <button key={c.id} type="button" class="palette__item" draggable
                      title={`Add ${c.name}`}
                      onDragStart={(e) => { e.dataTransfer?.setData(DRAG_COMPONENT, c.id); if (e.dataTransfer) e.dataTransfer.effectAllowed = 'copy'; }}
                      onClick={() => onAdd(c.id)}>
                {c.name}
              </button>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
