/** A page's state, beside its name: draft, held back, changed since publishing. */

import type { PageSummary } from '../api';

/** `brief`: in the page's menu, without what's merely waiting to be published. */
export function PageBadges({ p, brief = false }: { p: PageSummary; brief?: boolean }) {
  return (
    <>
      {p.is_item_template ? <span class="badge">Item page</span> : p.status === 'draft' && <span class="badge">Draft</span>}
      {p.hold ? <span class="badge badge--hold">Held back</span> : !brief && p.changed && p.status === 'published' && <span class="badge badge--changed" title="Different from what's on the site">Changed</span>}
    </>
  );
}
