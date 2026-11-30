/**
 * The app bar across the top of every screen: the logo, the main sections and the light/dark
 * switch. Everything is one click away.
 */

import { Link, usePath } from './router';
import { useSession } from './session';
import { useTheme } from './theme';

export const NAV = [
  { href: '/pages', label: 'Pages' },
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
  const current = (href: string) => path === href || path.startsWith(`${href}/`);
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
        <button type="button" class="app-bar__link app-bar__button"
                onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
                aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
                title={theme === 'dark' ? 'Light mode' : 'Dark mode'}>
          {theme === 'dark' ? '☀' : '☾'}
        </button>
        <span class="app-bar__account" title={user.email}>{user.name || user.email}</span>
        <button type="button" class="app-bar__link app-bar__button" onClick={() => void signOut()}>Log out</button>
      </div>
    </header>
  );
}
