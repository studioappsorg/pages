/**
 * The app bar across the top of every screen: Pages and Posts, the everyday work, then one Manage
 * button for the rest (0.39). On the page editor there's no second bar under it (0.40): Pages becomes
 * the page's own menu, and Preview sits beside Publish. On the right, on Pages' own install, the
 * light or dark switch, the palette (Appearance) and the menu under your name.
 */

import { Menu, MenuAction, MenuLink, PanelButtons } from '@studioapps/ui';
import type { ComponentChildren } from 'preact';
import { useEffect, useRef, useState } from 'preact/hooks';
import { setAdvanced, useAdvanced, useAdvancedFrom } from './advanced';
import { api, type Change, type PublishResult } from './api';
import { OPEN_PUBLISH } from './sides';
import { Link, usePath } from './router';
import { can, useCurrentSite } from './site';
import { CheckIcon, DesignIcon, MessagesIcon, MoonIcon, OwnerIcon, PaletteIcon, SettingsIcon, SunIcon } from './icons';
import { Appearance } from './pages/Appearance';
import { useSession } from './session';
import { useTheme } from './theme';
import { HUB } from './studio';

interface Section { href: string; label: string; needs: 'write' | 'edit' | 'manage'; also?: string[]; icon?: () => ComponentChildren }

/**
 * The main sections, and the least a person's role on the site needs for each (0.20). Design holds
 * templates, brand, sections and media; Settings holds visits and everything a site sets up once.
 * `also`: addresses inside a section. `icon`: it's in the Manage menu (0.39), not the bar itself.
 */
export const NAV: Section[] = [
  { href: '/pages', label: 'Pages', needs: 'edit' },
  { href: '/posts', label: 'Posts', needs: 'write' },
  { href: '/messages', label: 'Messages', needs: 'edit', icon: MessagesIcon },
  // Authors (write) reach Design for Media only; its other tabs need more.
  { href: '/design', label: 'Design', needs: 'write', also: ['/builder'], icon: DesignIcon },
  { href: '/settings', label: 'Settings', needs: 'edit', icon: SettingsIcon },
];
/** For the whole install, for owners; behind StudioHub it's the hub's. */
const OWNER: Section = { href: '/owner', label: 'Owner', needs: 'write', icon: OwnerIcon };

/** The logo on its own (sign-in screens). */
export function BrandMark() {
  return <div class="brand">◧ <span class="brand__accent">Pages</span></div>;
}

export function Brand() {
  return (
    <Link href="/" class="brand brand--link" aria-label="Pages home">
      ◧ <span class="brand__accent">Pages</span>
    </Link>
  );
}

/** "Olive Owner" → "OO"; an address → its first letter. */
function initials(name: string): string {
  const words = name.split('@')[0]!.trim().split(/\s+/).filter(Boolean);
  return ((words[0]?.[0] ?? '?') + (words.length > 1 ? words[words.length - 1]![0] : '')).toUpperCase();
}

const PHONE = window.matchMedia('(max-width: 760px)'); // as in styles.css
function usePhone(): boolean {
  const [phone, setPhone] = useState(PHONE.matches);
  useEffect(() => {
    const changed = () => setPhone(PHONE.matches);
    PHONE.addEventListener('change', changed);
    return () => PHONE.removeEventListener('change', changed);
  }, []);
  return phone;
}

function NavLink({ item, active, count = 0 }: { item: Section; active: boolean; count?: number }) {
  return (
    <Link href={item.href} class={`app-bar__link${active ? ' is-active' : ''}`} aria-current={active ? 'page' : undefined}>
      {item.label}{count > 0 && <span class="app-bar__count" aria-label={`${count} new`}>{count}</span>}
    </Link>
  );
}

/** `page`: the page editor's menu, in place of the Pages link; `status`: its saving; `tools`: Preview. */
export function AppBar({ page, status, tools }: { page?: ComponentChildren; status?: ComponentChildren; tools?: ComponentChildren } = {}) {
  const phone = usePhone();
  const path = usePath();
  const [, setTheme] = useTheme();
  const [appearance, setAppearance] = useState(false);
  // What's showing now: Appearance (look.js) can change it too, so follow the page itself.
  const [, redraw] = useState(0);
  useEffect(() => {
    const changed = () => redraw((n) => n + 1);
    window.addEventListener('studiolook', changed);
    return () => window.removeEventListener('studiolook', changed);
  }, []);
  const theme = document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light';
  const switchTheme = () => {
    const next = theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    setTheme(next);
    redraw((n) => n + 1);
  };
  const { user, signOut } = useSession();
  const name = user.name || user.email;
  const current = (href: string, also: string[] = []) => [href, ...also].some((h) => path === h || path.startsWith(`${h}/`));
  // Messages from contact forms: how many are new, checked when the screen changes and every few minutes.
  const { siteId, role } = useCurrentSite();
  const allowed = can(role);
  useAdvancedFrom(siteId);
  const advanced = useAdvanced();
  const [unread, setUnread] = useState(0);
  useEffect(() => {
    if (!siteId || !allowed.edit) return;
    const check = () => api.unreadMessages(siteId).then((r) => setUnread(r.unread), () => undefined);
    void check();
    const timer = window.setInterval(check, 180_000);
    window.addEventListener('ps-messages', check);
    return () => { window.clearInterval(timer); window.removeEventListener('ps-messages', check); };
  }, [siteId, path, allowed.edit]);
  const isIn = (item: Section) => current(item.href, item.also);
  const count = (item: Section) => (item.href === '/messages' ? unread : 0);
  const manage = [...NAV.filter((item) => item.icon && allowed[item.needs]), ...(!HUB && user.role === 'owner' ? [OWNER] : [])];
  const here = manage.find(isIn);
  return (
    <header class="app-bar">
      <Brand />
      <nav aria-label="Main" class="app-bar__nav">
        {NAV.filter((item) => !item.icon && allowed[item.needs]).map((item) => (
          item.href === '/pages' && page ? page : <NavLink key={item.href} item={item} active={isIn(item)} />
        ))}
        {/* One thing to manage (an author's Media, say) needs no menu. */}
        {manage.length === 1 && <NavLink item={manage[0]!} active={isIn(manage[0]!)} count={count(manage[0]!)} />}
        {manage.length > 1 && (
          // It reads as the section you're in, so you can always see where you are.
          <Menu path={path} active={Boolean(here)} label={<>
            {here ? here.label : 'Manage'}
            {unread > 0 && manage.some((m) => m.href === '/messages') && <span class="app-bar__count" aria-label={`${unread} new messages`}>{unread}</span>}
          </>}>
            {manage.map((item) => (
              <Link key={item.href} href={item.href} role="menuitem" aria-current={isIn(item) ? 'page' : undefined}
                    class={`app-menu__item manage__item${isIn(item) ? ' is-active' : ''}${item === OWNER && manage.length > 1 ? ' manage__item--apart' : ''}`}>
                {item.icon?.()}<span class="app-menu__label">{item.label}</span>
                {count(item) > 0 && <span class="app-bar__count">{count(item)} new</span>}
              </Link>
            ))}
            <button type="button" role="menuitemcheckbox" aria-checked={advanced} onClick={() => setAdvanced(!advanced)}
                    class="app-menu__item app-menu__action manage__item manage__item--apart"
                    title="Design visually, the section library, and the Settings most sites never need">
              <span class="manage__tick">{advanced && <CheckIcon />}</span><span class="app-menu__label">Show advanced tools</span>
            </button>
          </Menu>
        )}
        {status}
      </nav>
      <div class="app-bar__user">
        <PanelButtons />
        {tools}
        {allowed.edit && <PublishButton />}
        {/* As in Inbox: always in the bar, and on a phone in the menu under your name. */}
        {(HUB || !phone) && (
          <button type="button" class="app-bar__link app-bar__button"
                  onClick={switchTheme}
                  aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
                  title={theme === 'dark' ? 'Light mode' : 'Dark mode'}>
            {theme === 'dark' ? <SunIcon /> : <MoonIcon />}
          </button>
        )}
        {!HUB && !phone && (
          <button type="button" class="app-bar__link app-bar__button" onClick={() => setAppearance(true)}
                  aria-label="Appearance" title="Appearance: colours, text size and buttons"><PaletteIcon /></button>
        )}
        {/* As in Inbox. Behind StudioHub, it's in the hub's bar above. */}
        {!HUB && (
          <Menu label={phone ? <><span class="sr-only">Menu: {name}</span><span class="avatar" aria-hidden="true">{initials(name)}</span></> : name}
                align="right" path={path} active={current('/me')}
                buttonClass={phone ? 'app-bar__who' : ''}>
            {phone && <p class="app-bar__name"><strong>{name}</strong>{user.name && <span>{user.email}</span>}</p>}
            <MenuLink href="/me/account" label="Account" />
            {phone && <MenuAction label={theme === 'dark' ? 'Light mode' : 'Dark mode'} onClick={switchTheme} />}
            {phone && <MenuAction label="Appearance" onClick={() => setAppearance(true)} />}
            <MenuAction label="Sign out" onClick={() => void signOut()} />
          </Menu>
        )}
      </div>
      {appearance && <Appearance onClose={() => setAppearance(false)} />}
    </header>
  );
}

/** Publish the current site: choose which changed pages and posts go out, then say what happened. */
function PublishButton() {
  const { siteId } = useCurrentSite();
  const [busy, setBusy] = useState(false);
  const [changes, setChanges] = useState<Change[] | null>(null);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [result, setResult] = useState<PublishResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  // "Publish N changes" in What to do next opens this box.
  const opener = useRef<(() => Promise<void>) | null>(null);
  useEffect(() => {
    const open = () => void opener.current?.();
    window.addEventListener(OPEN_PUBLISH, open);
    return () => window.removeEventListener(OPEN_PUBLISH, open);
  }, []);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener('mousedown', close);
    return () => document.removeEventListener('mousedown', close);
  }, [open]);
  if (!siteId) return null;
  const key = (c: Change) => `${c.kind}:${c.id}`;
  const start = async () => {
    setOpen(true); setResult(null); setError(null); setChanges(null);
    try {
      const list = await api.changes(siteId);
      setChanges(list);
      setChosen(new Set(list.filter((c) => !c.hold).map(key)));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't check what's changed.");
    }
  };
  opener.current = start;
  const go = async () => {
    if (!changes) return;
    setBusy(true);
    setError(null);
    try {
      const pick = (kind: Change['kind']) => changes.filter((c) => c.kind === kind && chosen.has(key(c))).map((c) => c.id);
      setResult(await api.publish(siteId, { pages: pick('page'), items: pick('item') }));
      setChanges(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Publishing failed.');
    } finally {
      setBusy(false);
    }
  };
  const toggle = (c: Change, on: boolean) => {
    const next = new Set(chosen);
    if (on) next.add(key(c)); else next.delete(key(c));
    setChosen(next);
  };
  const leftOut = changes ? changes.length - chosen.size : 0;
  return (
    <div class="publish" ref={box}>
      <button type="button" class="btn btn--small btn--primary" disabled={busy} aria-expanded={open}
              onClick={() => (open && !result ? setOpen(false) : void start())}>
        {busy ? 'Publishing…' : 'Publish'}
      </button>
      {open && (
        <div class="publish__pop" role="dialog" aria-label="Publish">
          {error && <p class="notice notice--error">{error}</p>}
          {!result && !changes && !error && <p class="muted small">Checking what's changed…</p>}
          {!result && changes && (
            <>
              {changes.length === 0 ? (
                <p><strong>Nothing's changed</strong> in pages or posts since the last publish.</p>
              ) : (
                <>
                  <p><strong>{changes.length} {changes.length === 1 ? 'change' : 'changes'}</strong> since the last publish.
                    Untick any you're not ready to put live: the site keeps what it has now.</p>
                  <ul class="publish__changes" role="list">
                    {changes.map((c) => (
                      <li key={key(c)}>
                        <label class="check">
                          <input type="checkbox" checked={chosen.has(key(c))} onChange={(e) => toggle(c, e.currentTarget.checked)} />
                          <span>{c.title}
                            <small class="muted">
                              {c.kind === 'page' ? `Page ${c.where}` : c.where}
                              {c.new ? ' · new' : c.removed ? ' · taken off the site' : ' · changed'}
                              {c.hold ? ' · held back' : ''}
                            </small>
                          </span>
                        </label>
                      </li>
                    ))}
                  </ul>
                </>
              )}
              <p class="muted small">Brand, menu and settings changes always go out.</p>
              <button type="button" class="btn btn--small btn--primary" disabled={busy} onClick={() => void go()}>
                {busy ? 'Publishing…' : leftOut > 0 ? `Publish, keeping ${leftOut} back` : 'Publish'}
              </button>
            </>
          )}
          {result && (
            <>
              <p><strong>Published.</strong> {result.pages} pages and {result.items} items.
                {result.heldBack ? ` ${result.heldBack} kept as they were.` : ''}</p>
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
