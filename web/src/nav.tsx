/**
 * The app bar across the top of every screen: the logo, the main sections and the light/dark
 * switch. Everything is one click away.
 */

import { useEffect, useRef, useState } from 'preact/hooks';
import { api, type PublishResult } from './api';
import { Link, usePath } from './router';
import { useCurrentSite } from './site';
import { useSession } from './session';
import { useTheme } from './theme';
import { HUB } from './studio';

export const NAV = [
  { href: '/pages', label: 'Pages' },
  { href: '/library', label: 'Library' },
  { href: '/collections', label: 'Collections' },
  { href: '/media', label: 'Media' },
  { href: '/templates', label: 'Templates' },
  { href: '/settings', label: 'Settings' },
];

/** The logo on its own (sign-in screens). */
export function BrandMark() {
  return <div class="brand">◧ <span class="brand__accent">Publish</span>Studio</div>;
}

export function Brand() {
  return (
    <Link href="/pages" class="brand brand--link" aria-label="PublishStudio home">
      ◧ <span class="brand__accent">Publish</span>Studio
    </Link>
  );
}

export function AppBar() {
  const path = usePath();
  const [theme, setTheme] = useTheme();
  const { user, signOut } = useSession();
  const current = (href: string) => path === href || path.startsWith(`${href}/`) || (href === '/library' && path === '/builder');
  return (
    <header class="app-bar">
      <Brand />
      <nav aria-label="Main" class="app-bar__nav">
        {NAV.map((item) => (
          <Link key={item.href} href={item.href} class={`app-bar__link${current(item.href) ? ' is-active' : ''}`}
                aria-current={current(item.href) ? 'page' : undefined}>
            {item.label}
          </Link>
        ))}
      </nav>
      <div class="app-bar__user">
        {user.role === 'owner' && <PublishButton />}
        <button type="button" class="app-bar__link app-bar__button"
                onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
                aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
                title={theme === 'dark' ? 'Light mode' : 'Dark mode'}>
          {theme === 'dark' ? '☀' : '☾'}
        </button>
        {/* Behind StudioHub, the hub's bar above has the person's menu and signing out. */}
        {!HUB && <span class="app-bar__account" title={user.email}>{user.name || user.email}</span>}
        {!HUB && <button type="button" class="app-bar__link app-bar__button" onClick={() => void signOut()}>Log out</button>}
      </div>
    </header>
  );
}

/** Publish the current site, and say what happened. */
function PublishButton() {
  const { siteId } = useCurrentSite();
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<PublishResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [open]);
  if (!siteId) return null;
  const go = async () => {
    setBusy(true);
    setError(null);
    setOpen(true);
    try {
      setResult(await api.publish(siteId));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Publishing failed.');
    } finally {
      setBusy(false);
    }
  };
  return (
    <div class="publish" ref={box}>
      <button type="button" class="btn btn--small btn--primary" disabled={busy} onClick={() => void go()}>
        {busy ? 'Publishing…' : 'Publish'}
      </button>
      {open && (result || error) && (
        <div class="publish__pop" role="status">
          {error ? <p class="notice notice--error">{error}</p> : result && (
            <>
              <p><strong>Published.</strong> {result.pages} pages and {result.items} items.</p>
              <p class="muted small">
                {result.written} files written, {result.unchanged} unchanged{result.removed ? `, ${result.removed} removed` : ''}.
              </p>
              {result.warnings.map((w) => <p key={w} class="notice">{w}</p>)}
              <a class="btn btn--small" href={api.publishedUrl(siteId)} target="_blank" rel="noopener">View the published site ↗</a>
            </>
          )}
        </div>
      )}
    </div>
  );
}
