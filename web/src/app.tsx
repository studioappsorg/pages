import { useEffect, useState } from 'preact/hooks';
import { AppBar } from './nav';
import { match, navigate, usePath } from './router';
import { Collections } from './pages/Collections';
import { Editor } from './pages/Editor';
import { Media } from './pages/Media';
import { Settings } from './pages/Settings';
import { Soon } from './pages/Soon';
import { Templates } from './pages/Templates';
import { LibraryScreen } from './pages/Library';
import { Messages } from './pages/Messages';

export function App() {
  const path = usePath();
  useEffect(() => {
    if (path === '/' || path === '') navigate('/pages', { replace: true });
  }, [path]);

  let screen;
  const page = match('/pages/:site/:page', path);
  const site = match('/pages/:site', path);
  if (page) screen = <Editor siteId={page.site!} pageId={page.page!} />;
  else if (site) screen = <Editor siteId={site.site!} />;
  else if (path === '/pages') screen = <Editor />;
  else if (path === '/templates') screen = <Templates />;
  else if (path === '/library') screen = <LibraryScreen />;
  else if (path === '/messages') screen = <Messages />;
  else if (path === '/builder') screen = <LazyBuilder />;
  else if (path === '/settings') screen = <Settings />;
  else if (path === '/collections' || path.startsWith('/collections/')) {
    const [, , collection, item] = path.split('/');
    screen = <Collections collectionId={collection} itemId={item} />;
  }
  else if (path === '/media') screen = <Media />;
  else screen = <Soon title="Not found" text="There's no screen at this address." />;

  return (
    <div class="shell">
      <AppBar />
      {screen}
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
