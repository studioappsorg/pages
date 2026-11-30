/** The component palette: click to add after the selected section, or drag into the outline. */

import type { Component } from '../api';
import { DRAG_COMPONENT } from './Outline';

const ORDER = ['Headers', 'Content', 'Layout', 'Actions', 'Footers'];

export function Palette({ components, onAdd }: { components: Component[]; onAdd: (id: string) => void }) {
  const groups = new Map<string, Component[]>();
  for (const c of components) groups.set(c.category, [...(groups.get(c.category) ?? []), c]);
  const rank = (name: string) => (ORDER.includes(name) ? ORDER.indexOf(name) : ORDER.length);
  const names = [...groups.keys()].sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
  return (
    <div class="palette">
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
