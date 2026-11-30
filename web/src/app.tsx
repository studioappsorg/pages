import { useEffect } from 'preact/hooks';
import { AppBar } from './nav';
import { match, navigate, usePath } from './router';
import { Editor } from './pages/Editor';
import { Media } from './pages/Media';
import { Settings } from './pages/Settings';
import { Soon } from './pages/Soon';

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
  else if (path === '/templates')
    screen = <Soon title="Templates" version="0.4"
                   text="Installed templates as a grid of cards, with live preview, activate, upload (.zip) and export." />;
  else if (path === '/settings') screen = <Settings />;
  else if (path === '/media') screen = <Media />;
  else screen = <Soon title="Not found" text="There's no screen at this address." />;

  return (
    <div class="shell">
      <AppBar />
      {screen}
    </div>
  );
}
