/**
 * The panel beside the screens, on the left: what to do next, from the site as it is now (changes
 * waiting to go live, new messages, an address still to set). On the right there's only ever the
 * page editor's section (0.40).
 */

import type { PanelContent } from '@studioapps/ui';
import { useEffect, useState } from 'preact/hooks';
import { api, type Change, type Publishing, type VisitSummary } from './api';
import { CHANGED } from './parts';
import { Link } from './router';
import { can, useCurrentSite } from './site';

/** Opens the Publish box in the top bar (nav.tsx listens for it). */
export const OPEN_PUBLISH = 'ps-open-publish';

interface Overview {
  changes: Change[] | null;
  unread: number;
  publishing: Publishing | null;
  visits: VisitSummary | null;
  posts: number;
}

// ---------------------------------------------------------------------------
// Left: what to do next

/** Read afresh on each screen, so it's right after something's been saved or published. */
export function useNextSteps(path: string): PanelContent {
  const { siteId, role } = useCurrentSite();
  const allowed = can(role);
  const [o, setO] = useState<Overview | null>(null);
  const [again, setAgain] = useState(0);
  useEffect(() => {
    const look = () => setAgain((n) => n + 1);
    window.addEventListener(CHANGED, look);
    return () => window.removeEventListener(CHANGED, look);
  }, []);
  useEffect(() => {
    if (!siteId) return;
    let current = true;
    const quiet = <T,>(p: Promise<T>) => p.catch(() => null);
    void Promise.all([
      allowed.edit ? quiet(api.changes(siteId)) : Promise.resolve(null),
      allowed.edit ? quiet(api.unreadMessages(siteId)) : Promise.resolve(null),
      allowed.manage ? quiet(api.publishing(siteId)) : Promise.resolve(null),
      allowed.edit ? quiet(api.visits(siteId)) : Promise.resolve(null),
      quiet(api.collections(siteId)),
    ]).then(([changes, unread, publishing, visits, collections]) => {
      if (!current) return;
      setO({
        changes, unread: unread?.unread ?? 0, publishing, visits,
        posts: (collections ?? []).reduce((n, c) => n + (c.items ?? 0), 0),
      });
    });
    return () => { current = false; };
  }, [siteId, path, role, again]);
  const waiting = o ? (o.changes?.length ? 1 : 0) + (o.unread ? 1 : 0) + (o.publishing && !o.publishing.url ? 1 : 0) : 0;
  return {
    title: 'What to do next',
    count: waiting,
    body: o && <NextSteps o={o} allowed={allowed} />,
  };
}

function Next({ href, title, detail, urgent, onClick }: {
  href: string; title: string; detail?: string; urgent?: boolean; onClick?: () => void;
}) {
  return (
    <li class={`next${urgent ? ' next--urgent' : ''}`}>
      {onClick
        ? <button type="button" class="next__link" onClick={onClick}><strong>{title}</strong>{detail && <span>{detail}</span>}</button>
        : <Link href={href} class="next__link"><strong>{title}</strong>{detail && <span>{detail}</span>}</Link>}
    </li>
  );
}

function NextSteps({ o, allowed }: { o: Overview; allowed: ReturnType<typeof can> }) {
  const changes = o.changes ?? [];
  const week = o.visits?.week;
  return (
    <>
      <ul class="next-list">
        {changes.length > 0 && (
          <Next href="/pages" urgent title={`Publish ${changes.length === 1 ? '1 change' : `${changes.length} changes`}`}
                detail="Saved, but not on your live site yet." onClick={() => window.dispatchEvent(new Event(OPEN_PUBLISH))} />
        )}
        {o.unread > 0 && (
          <Next href="/messages" urgent title={o.unread === 1 ? 'Read 1 new message' : `Read ${o.unread} new messages`} detail="From your site's contact forms." />
        )}
        {o.publishing && !o.publishing.url && (
          <Next href="/settings/site" title="Set your site's address" detail="For the sitemap, feeds and links shared on social media." />
        )}
        {allowed.edit && <Next href="/pages" title="Change a page" detail="Click a section to change its words and pictures." />}
        <Next href="/posts" title={o.posts ? 'Write a post' : 'Write your first post'} detail="News, guides or anything you publish often." />
        {allowed.manage && <Next href="/design/templates" title="Change the look" detail="Pick a template, or set your colours and logo." />}
      </ul>
      {week && (
        <>
          <h3 class="side-title">This week</h3>
          <Link href="/settings/visits" class="side-stat">
            <strong>{week.visitors.toLocaleString()}</strong> {week.visitors === 1 ? 'visitor' : 'visitors'}
            <span class="muted"> · {week.views.toLocaleString()} {week.views === 1 ? 'page view' : 'page views'}</span>
          </Link>
        </>
      )}
    </>
  );
}
