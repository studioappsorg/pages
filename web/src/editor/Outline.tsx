/**
 * The page's sections, top to bottom. Drag a row (or a component from the palette) to place it;
 * the arrow buttons do the same from the keyboard.
 */

import { useState } from 'preact/hooks';
import type { Component, Section } from '../api';
import { humanise } from '../ui';

export const DRAG_COMPONENT = 'application/x-publishstudio-component';
const DRAG_SECTION = 'application/x-publishstudio-section';

export function summary(section: Section, component: Component | undefined): string {
  for (const key of ['heading', 'title', 'quote', 'text', 'label', 'body']) {
    const v = section.values[key];
    if (typeof v === 'string' && v.trim()) {
      // A site value shows by name ("Footer text"), not as {{globals.footerText}}.
      const named = v.trim().replace(/\{\{\s*globals\.([A-Za-z_][A-Za-z0-9_]*)\s*\}\}/g, (_, k: string) => humanise(k));
      return named.replace(/[#*_>`]/g, '').slice(0, 60);
    }
  }
  return component?.name ?? section.component;
}

export function Outline({ sections, components, selected, onSelect, onMove, onDropComponent, onDuplicate, onDelete }: {
  sections: Section[];
  components: Map<string, Component>;
  selected: string | null;
  onSelect: (id: string) => void;
  onMove: (from: number, to: number) => void;
  onDropComponent: (componentId: string, position: number) => void;
  onDuplicate: (id: string) => void;
  onDelete: (id: string) => void;
}) {
  const [dropAt, setDropAt] = useState<number | null>(null);

  const onDragOver = (event: DragEvent, index: number) => {
    const types = event.dataTransfer?.types ?? [];
    if (!types.includes(DRAG_SECTION) && !types.includes(DRAG_COMPONENT)) return;
    event.preventDefault();
    const row = event.currentTarget as HTMLElement;
    const box = row.getBoundingClientRect();
    setDropAt(event.clientY > box.top + box.height / 2 ? index + 1 : index);
  };
  const onDrop = (event: DragEvent) => {
    event.preventDefault();
    const at = dropAt;
    setDropAt(null);
    if (at === null || !event.dataTransfer) return;
    const component = event.dataTransfer.getData(DRAG_COMPONENT);
    if (component) return onDropComponent(component, at);
    const from = Number(event.dataTransfer.getData(DRAG_SECTION));
    if (Number.isInteger(from) && from !== at && from + 1 !== at) onMove(from, at > from ? at - 1 : at);
  };

  if (!sections.length) {
    return (
      <div class={`outline-empty${dropAt !== null ? ' is-drop' : ''}`}
           onDragOver={(e) => { e.preventDefault(); setDropAt(0); }} onDragLeave={() => setDropAt(null)} onDrop={onDrop}>
        This page is empty. Add a section below, or drag one here.
      </div>
    );
  }

  return (
    <ol class="outline" onDragLeave={(e) => { if (e.currentTarget === e.target) setDropAt(null); }} onDrop={onDrop}>
      {sections.map((s, i) => {
        const component = components.get(s.component);
        return (
          <li key={s.id}
              class={`outline__row${s.id === selected ? ' is-selected' : ''}${dropAt === i ? ' drop-before' : ''}${dropAt === i + 1 && i === sections.length - 1 ? ' drop-after' : ''}`}
              draggable
              onDragStart={(e) => { e.dataTransfer?.setData(DRAG_SECTION, String(i)); if (e.dataTransfer) e.dataTransfer.effectAllowed = 'move'; }}
              onDragEnd={() => setDropAt(null)}
              onDragOver={(e) => onDragOver(e, i)}>
            <span class="outline__grip" aria-hidden="true">⠿</span>
            <button type="button" class="outline__main" aria-current={s.id === selected ? 'true' : undefined}
                    onClick={() => onSelect(s.id)}>
              <span class="outline__name">{component?.name ?? `${s.component} (not installed)`}</span>
              <span class="outline__summary">{summary(s, component)}</span>
            </button>
            <span class="outline__tools">
              <button type="button" class="icon-btn" aria-label="Move up" disabled={i === 0} onClick={() => onMove(i, i - 1)}>↑</button>
              <button type="button" class="icon-btn" aria-label="Move down" disabled={i === sections.length - 1}
                      onClick={() => onMove(i, i + 1)}>↓</button>
              <button type="button" class="icon-btn" aria-label="Duplicate" title="Duplicate" onClick={() => onDuplicate(s.id)}>⧉</button>
              <button type="button" class="icon-btn icon-btn--danger" aria-label="Delete" title="Delete" onClick={() => onDelete(s.id)}>✕</button>
            </span>
          </li>
        );
      })}
    </ol>
  );
}
