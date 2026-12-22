/**
 * The panels beside the screens, as in the other Studio apps. Left: what to do next, from the
 * site as it is now (changes waiting to go live, new messages, an address still to set). Right:
 * how to do what this screen is for, in a few numbered steps.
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

// ---------------------------------------------------------------------------
// Right: how to

interface Help { title?: string; steps?: string[]; good?: string[] }

/** Most specific first. */
const HELP: Array<[RegExp, Help]> = [
  [/^\/me\/sign-in/, {
    title: 'Signing in',
    steps: [
      'Press Set up beside Authenticator app, or Add a passkey.',
      'Follow what your phone or computer asks.',
      'Save the ten recovery codes somewhere safe.',
    ],
    good: ['A passkey signs you in with your fingerprint, face or screen lock, without a password.'],
  }],
  [/^\/me\/appearance/, {
    title: 'How Pages looks to you',
    steps: ['Choose light or dark, a background and a colour. Each shows straight away.', 'Press Use the standard look to go back.'],
    good: ['Only you see it, on any computer you sign in on. Your websites have their own look, in Design.'],
  }],
  [/^\/owner\/people/, {
    title: 'People',
    steps: ['Press Add a person, and give their email and what they can do.', 'They get an email to choose their own password.', 'Click someone to change their sites or role, or to remove them.'],
    good: ['Authors write posts. Editors change pages too. Managers run a site. Owners have everything.'],
  }],
  [/^\/owner\/activity/, { title: 'Activity', steps: ['The newest is at the top. Use the buttons underneath to go further back.'] }],
  [/^\/owner\/business/, {
    title: 'Your business',
    steps: ['Upload your logo, one for light backgrounds and one for dark.', 'Fill in your name and colour, then press Save.'],
    good: ['These are for the sign-in page and Pages\' emails. Each website\'s own look is in Design, then Brand.'],
  }],
  [/^\/owner\/email/, {
    title: 'Sending email',
    steps: ['Copy the server, username and password from your email provider.', 'Press Save, then Send a test.', 'On each site, say where its messages go: Settings, then Email.'],
  }],
  [/^\/owner\/designs/, {
    title: 'Email designs',
    steps: ['Click an email to change its words.', 'Look at it in light, dark and plain text.', 'Press Send me a test, then Save.'],
    good: ['Reset to default brings the original wording back.'],
  }],
  [/^\/pages/, {
    title: 'Changing a page',
    steps: [
      'Click a section, here or in the preview, to change its words and pictures.',
      'Changes save as you type, and the preview follows.',
      'Press + Add section for more, and Publish at the top when you\'re ready.',
    ],
    good: [
      'Drag sections, or use the arrows, to put them in order.',
      'Page settings has the page\'s address, its search description, drafts and its history.',
      'Pages lists every page, and makes new ones.',
    ],
  }],
  [/^\/posts/, {
    title: 'Posts',
    steps: [
      'Press New post, or click one on the left.',
      'Write it, then press Preview to see it as visitors will.',
      'Tick Published when it\'s ready, then Publish at the top.',
    ],
    good: ['Post settings has its date (a future date schedules it), its address and its history.'],
  }],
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
      'Press Choose to start from a ready-made look.',
      'Press Change beside any part to make it yours: logo, colours, fonts and more.',
      'Watch the preview, then press Save brand. Every page follows.',
    ],
    good: ['Sections take their colours from here, so the whole site always matches.'],
  }],
  [/^\/design\/sections/, {
    title: 'Sections',
    steps: [
      'These are the kinds of section your pages can use, such as Hero or Gallery.',
      'Choose one under Section to see its layouts, in your brand.',
      'When you add that section to a page, you choose one of these layouts.',
    ],
    good: ['Duplicate and edit makes a layout of your own to change.', 'Packs bring in more sections from a file: press Packs.'],
  }],
  [/^\/design\/media/, {
    title: 'Media',
    steps: ['Press Upload, or drop files here.', 'Use them in any section that has a picture, file or video.'],
    good: ['Pictures are made smaller for the web, and camera and location details are removed.'],
  }],
  [/^\/settings\/visits/, {
    title: 'Visits',
    steps: ['See how many people visited, and your most-read pages.', 'Press a button under Detailed visits to see where visitors are, where they came from and what they used.', 'Press Recent visits to follow one visit page by page.'],
    good: ['Detailed visits ask each visitor first, and only record those who accept. Turn them on under Site.'],
  }],
  [/^\/settings\/values/, {
    title: 'Site values',
    steps: ['Click a value to change it, then press Save.', 'Write {{globals.key}} in any text to use it.'],
    good: ['Owners choose which values there are with Choose which values.'],
  }],
  [/^\/settings\/apps/, {
    title: 'Studio Apps',
    steps: ['Press Connect beside Forms or Campaign.', 'Paste its address and an API key made in that app, then press Save and check.'],
    good: ['Then the Form and Newsletter signup sections can be added to pages.'],
  }],
  [/^\/settings\/connections/, {
    title: 'Connections',
    steps: ['Press Add a connection, and give the API\'s address and key.', 'List the paths your sections may call, then press Save.'],
    good: ['The key never reaches visitors: they ask through your site\'s own address.'],
  }],
  [/^\/settings\/hooks/, {
    title: 'Hooks',
    steps: ['Press Add a hook, and choose when it\'s called and the address.', 'Press Done, then Save hooks.', 'Copy a new hook\'s secret from its row straight away.'],
  }],
  [/^\/settings\/menu/, {
    steps: ['Press Add a link, or click a link to change it.', 'Choose the page it opens, then press Done.', 'Use the arrows to put the links in order, then press Save changes.'],
  }],
  [/^\/settings\/people/, {
    steps: ['Press Give this site to someone.', 'Choose who, and what they may do: Author, Editor or Manager.', 'Press Add. To change someone\'s role later, choose it on their row.'],
    good: ['Authors write posts. Editors change pages too. Managers can change everything.'],
  }],
  [/^\/settings\/site/, {
    title: 'Site',
    steps: ['Each line shows how your site is set now.', 'Press Change beside one to change it, then Save changes in the pop-up.'],
    good: ['Set the address once your site is live, so links shared on social media work.'],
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
