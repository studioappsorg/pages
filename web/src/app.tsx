import type { ComponentChildren } from 'preact';
import { useEffect, useState } from 'preact/hooks';
import { openDrawer, Workspace } from '@studioapps/ui';
import { AppBar, NAV } from './nav';
import { can, useCurrentSite } from './site';
import { match, navigate, usePath } from './router';
import { useNextSteps } from './sides';
import { Collections } from './pages/Collections';
import { Design, DESIGN_TABS } from './pages/Design';
import { Editor } from './pages/Editor';
import { MANAGER_SETTINGS, Settings } from './pages/Settings';
import { Soon } from './pages/Soon';
import { Messages } from './pages/Messages';
import { Account } from './pages/Account';
import { Owner } from './pages/Owner';
import { useSession } from './session';
import { HUB } from './studio';

/**
 * Addresses from before 0.28, when each of these had its own place in the top bar. Old links
 * and bookmarks still arrive at the same screen.
 */
const MOVED: Array<[string, string]> = [
  ['/collections', '/posts'],
  ['/templates', '/design/templates'],
  ['/library', '/design/sections'],
  ['/media', '/design/media'],
  ['/visits', '/settings/visits'],
  ['/me/sign-in', '/me/account'],
  ['/me/appearance', '/me/account'],
];

function movedTo(path: string): string | null {
  for (const [from, to] of MOVED) {
    if (path === from) return to;
    if (path.startsWith(`${from}/`)) return to + path.slice(from.length);
  }
  return null;
}

export function App() {
  const path = usePath();
  const { sites, role } = useCurrentSite();
  const { user } = useSession();
  const allowed = can(role);
  const moved = movedTo(path);
  useEffect(() => {
    if (moved) {
      navigate(moved + location.search, { replace: true });
      return;
    }
    // Authors write posts: their screens are Posts and Media (0.20).
    const home = role === 'author' ? '/posts' : '/pages';
    if (path === '/' || path === '') navigate(home, { replace: true });
    else if (path === '/settings') navigate('/settings/site', { replace: true });
    else if (path === '/me') navigate('/me/account', { replace: true });
    else if (path === '/owner') navigate('/owner/people', { replace: true });
    else if (path.startsWith('/owner/') && role && role !== 'owner') navigate(home, { replace: true });
    else if (path === '/design' && role) navigate(DESIGN_TABS.find((t) => allowed[t.needs])?.href ?? home, { replace: true });
    else if (role) {
      const opens = (href: string) => path === href || path.startsWith(`${href}/`);
      const tab = DESIGN_TABS.find((t) => opens(t.href));
      const blocked = NAV.some((n) => opens(n.href) && !allowed[n.needs])
        || (opens('/builder') && !allowed.manage)
        || (tab !== undefined && !allowed[tab.needs]);
      if (blocked) navigate(home, { replace: true });
      else if (!allowed.manage && MANAGER_SETTINGS.some(opens)) navigate('/settings/site', { replace: true });
    }
  }, [path, role]);
  // A link in a side panel closes its drawer on the way (narrow screens).
  useEffect(() => openDrawer(null), [path]);

  // The person's own settings and the install's (0.38): on its own, and whatever sites they have.
  if (!HUB && path.startsWith('/me/')) return <Framed path={path}><Account /></Framed>;
  if (!HUB && path.startsWith('/owner/') && user.role === 'owner') {
    return <Framed path={path}><Owner address={path + location.search} /></Framed>;
  }

  if (sites && sites.length === 0) {
    return (
      <div class="shell">
        <AppBar />
        <Soon title="No sites yet" text="You haven't been given a site to work on. Ask an owner or the site's manager to add you." />
      </div>
    );
  }
  if (moved) return null;

  const address = path + location.search;
  const page = match('/pages/:site/:page', path);
  const site = match('/pages/:site', path);
  // The page editor and Posts: their own side panels (a page's sections; the posts).
  let full: ComponentChildren = null;
  if (page) full = <Editor siteId={page.site!} pageId={page.page!} />;
  else if (site) full = <Editor siteId={site.site!} />;
  else if (path === '/pages') full = <Editor />;
  else if (path === '/builder') full = <LazyBuilder />;
  else if (path === '/posts' || path.startsWith('/posts/')) {
    const [, , collection, item] = path.split('/');
    full = <Collections collectionId={collection} itemId={item} />;
  }
  if (full) {
    // The editors bring their own panels (0.30); the builder fills the window as before.
    return (
      <div class={`shell${path === '/builder' ? '' : ' shell--app'}`}>
        {/* The page editor has its page and preview menus in the bar, so it draws the bar itself (0.40). */}
        {!path.startsWith('/pages') && <AppBar />}
        {full}
      </div>
    );
  }

  // Everything else sits beside What to do next.
  let screen: ComponentChildren;
  if (path === '/messages') screen = <Messages />;
  else if (path.startsWith('/design/')) screen = <Design address={address} />;
  else if (path.startsWith('/settings/')) screen = <Settings address={address} />;
  else if (['/design', '/settings', '/me', '/owner'].includes(path)) return null; // on its way to the first tab
  else screen = <Soon title="Not found" text="There's no screen at this address." />;
  return <Framed path={path}>{screen}</Framed>;
}

function Framed({ path, children }: { path: string; children: ComponentChildren }) {
  const left = useNextSteps(path);
  return (
    <div class="shell shell--app">
      <AppBar />
      <Workspace left={left}>
        <main class="content"><div class="content__page">{children}</div></main>
      </Workspace>
    </div>
  );
}

/** The section builder brings GrapesJS, so it's loaded only when it's opened. */
function LazyBuilder() {
  const [mod, setMod] = useState<typeof import('./pages/Builder') | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { void import('./pages/Builder').then(setMod, (e: Error) => setError(e.message)); }, []);
  if (error) return <Soon title="Couldn't open the builder" text={error} />;
  return mod ? <mod.Builder /> : <main class="content"><p class="muted">Opening the section builder…</p></main>;
}
