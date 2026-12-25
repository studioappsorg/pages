/**
 * All of the site's pages: open one, or tidy up. Tick any number and delete them together, or
 * use a row's bin for just that one. The home page, and pages a collection needs, say why they stay.
 */

import { Pages } from '@studioapps/ui';
import type { PageSummary } from '../api';
import { BinIcon } from '../icons';
import { PageBadges } from './PageBadges';

/** Why a page can't be deleted, or null when it can. */
function stays(p: PageSummary): string | null {
  if (p.slug === '/') return 'Home page';
  if (p.used_by) return `Needed by ${p.used_by}`;
  return null;
}

export function AllPages({ pages, current, chosen, onChosen, onOpen, onDelete }: {
  pages: PageSummary[];
  current: string | null | undefined;
  /** The ticked pages, by id. */
  chosen: Set<string>;
  onChosen: (ids: Set<string>) => void;
  onOpen: (id: string) => void;
  onDelete: (pages: PageSummary[]) => void;
}) {
  const free = pages.filter((p) => !stays(p));
  const all = free.length > 0 && free.every((p) => chosen.has(p.id));
  const toggle = (id: string, on: boolean) => {
    const next = new Set(chosen);
    if (on) next.add(id);
    else next.delete(id);
    onChosen(next);
  };
  return (
    <>
      {free.length > 1 && (
        <label class="check page-list__all">
          <input type="checkbox" checked={all} ref={(el) => { if (el) el.indeterminate = !all && chosen.size > 0; }}
                 onChange={(e) => onChosen(new Set(e.currentTarget.checked ? free.map((p) => p.id) : []))} />
          <span>Select all{chosen.size > 0 ? ` · ${chosen.size} selected` : ''}</span>
        </label>
      )}
      <Pages items={pages} row={54} head={pages.some((p) => p.used_by) ? 90 : 44}>
        {(shown) => (
          <ul class="page-list">
            {shown.map((p) => {
              const why = stays(p);
              return (
                <li key={p.id} class={`page-list__row${chosen.has(p.id) ? ' is-chosen' : ''}`}>
                  <input type="checkbox" checked={chosen.has(p.id)} disabled={!!why} title={why ?? undefined}
                         aria-label={`Select ${p.title}`} onChange={(e) => toggle(p.id, e.currentTarget.checked)} />
                  <button type="button" class={`page-list__item${p.id === current ? ' is-active' : ''}`}
                          aria-current={p.id === current ? 'page' : undefined} onClick={() => onOpen(p.id)}>
                    <span class="page-list__title">{p.title}<PageBadges p={p} /></span>
                    <span class="page-list__meta">{p.slug} · {p.visual ? 'designed visually' : `${p.section_count} sections`}</span>
                  </button>
                  {why ? <span class="page-list__why">{why}</span> : (
                    <button type="button" class="icon-btn page-list__bin" aria-label={`Delete ${p.title}`} title="Delete this page"
                            onClick={() => onDelete([p])}><BinIcon /></button>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </Pages>
      {pages.some((p) => p.used_by) && (
        <p class="hint page-list__note">Don't want the blog, or another set of posts? Open <strong>Posts</strong>, choose it, press ⚙ and delete it. Its pages can then be deleted here.</p>
      )}
    </>
  );
}
