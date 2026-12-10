/**
 * The panels beside the screens, as in the other Studio apps. Left: what to do next, from the
 * site as it is now (changes waiting to go live, new messages, an address still to set). Right:
 * how to do what this screen is for, in a few numbered steps.
 */

import type { PanelContent } from '@studioapps/ui';
import { useEffect, useState } from 'preact/hooks';
import { api, type Change, type Publishing, type VisitSummary } from './api';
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
  }, [siteId, path, role]);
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

// ---------------------------------------------------------------------------
// Right: how to

interface Help { title?: string; steps?: string[]; good?: string[] }

/** Most specific first. */
const HELP: Array<[RegExp, Help]> = [
  [/^\/messages/, {
    title: 'Messages',
    steps: [
      'Messages people send through your site\'s contact forms arrive here.',
      'Click one to read it. Reply from your own email.',
      'To have them emailed to you too, go to Settings, then Email.',
    ],
    good: ['A contact form is a section: add one to any page with + Add section.'],
  }],
  [/^\/design\/templates/, {
    title: 'Templates',
    steps: [
      'Press Live preview to see your site in another template.',
      'Press Activate to use it. Your pages, words and pictures stay.',
      'Press Customise on the active one to change its colours and logo.',
    ],
    good: ['Export as template saves your site as a template of your own, to use again or share.'],
  }],
  [/^\/design\/brand/, {
    title: 'Brand',
    steps: [
      'Choose a look to start from, or set your own colours.',
      'Add your logo, and a dark version if you have one.',
      'Pick the fonts, then press Save. Every page follows.',
    ],
    good: ['Sections take their colours from here, so the whole site always matches.'],
  }],
  [/^\/design\/sections/, {
    title: 'Sections',
    steps: [
      'These are the kinds of section your pages can use, such as Hero or Gallery.',
      'Choose one on the left to see its layouts, in your brand.',
      'When you add that section to a page, you choose one of these layouts.',
    ],
    good: ['Duplicate and edit makes a layout of your own to change.', 'Packs bring in more sections from a file.'],
  }],
  [/^\/design\/media/, {
    title: 'Media',
    steps: ['Press Upload, or drop files here.', 'Use them in any section that has a picture, file or video.'],
    good: ['Pictures are made smaller for the web, and camera and location details are removed.'],
  }],
  [/^\/settings\/visits/, {
    title: 'Visits',
    steps: ['See how many people visit, and which pages they read.', 'Turn on detailed visits under Site, then Publishing, to see where visitors come from.'],
    good: ['Detailed visits ask each visitor first, and only record those who accept.'],
  }],
  [/^\/settings\/menu/, {
    steps: ['Press Add a link, then choose the page it opens.', 'Use the arrows to put the links in order.', 'Press Save.'],
  }],
  [/^\/settings\/people/, {
    steps: ['Under Give this site to, choose someone.', 'Choose what they may do: Author, Editor or Manager.', 'Press Add.'],
    good: ['Authors write posts. Editors change pages too. Managers can change everything.'],
  }],
  [/^\/settings\/email/, {
    steps: ['Choose where messages from your contact forms are sent.', 'Press Save, then Send a test email.'],
  }],
  [/^\/settings/, {
    title: 'Settings',
    steps: ['Choose a tab along the top.', 'Change what you need, then press Save on that tab.'],
    good: ['Most people only need Site and Menu. The other tabs are there when you need them.'],
  }],
];

export function helpFor(path: string): PanelContent {
  const found = HELP.find(([pattern]) => pattern.test(path))?.[1];
  return {
    title: 'How to',
    body: found ? (
      <div class="howto">
        {found.title && <h3 class="side-title">{found.title}</h3>}
        {found.steps && (
          <ol class="howto__steps">
            {found.steps.map((s, n) => <li key={n}><span class="howto__n" aria-hidden="true">{n + 1}</span><span>{s}</span></li>)}
          </ol>
        )}
        {found.good && (
          <>
            <h3 class="side-title">Good to know</h3>
            <ul class="howto__good">{found.good.map((g, n) => <li key={n}>{g}</li>)}</ul>
          </>
        )}
      </div>
    ) : <p class="muted">Choose something to work on.</p>,
  };
}
