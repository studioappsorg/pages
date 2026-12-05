/**
 * Which site the app is working on. The editor's address says (/pages/<site>/…); other screens
 * use the last one opened, or the first site.
 */

import { useEffect, useRef, useState } from 'preact/hooks';
import { api, type SiteRole, type SiteSummary } from './api';
import { isString, setPref, usePref } from './prefs';

export function rememberSite(siteId: string): void {
  setPref('site', siteId);
}

/** A link from StudioHub's Home names the site it's about (?site=…): open that one. */
function siteFromLink(): void {
  const params = new URLSearchParams(location.search);
  const linked = params.get('site');
  if (!linked) return;
  setPref('site', linked);
  params.delete('site');
  const rest = params.toString();
  history.replaceState(history.state, '', location.pathname + (rest ? `?${rest}` : '') + location.hash);
}
siteFromLink();

export function useCurrentSite(): {
  siteId: string | null; sites: SiteSummary[] | null; error: string | null; role: SiteRole | null;
} {
  const [remembered] = usePref<string>('site', '', isString);
  const [sites, setSites] = useState<SiteSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.sites().then(setSites, (e: Error) => setError(e.message));
  }, []);
  // A site made since the list was loaded (Templates → Start a new site): load it again, rather
  // than quietly falling back to the first site.
  const asked = useRef<string | null>(null);
  useEffect(() => {
    if (sites && remembered && asked.current !== remembered && !sites.some((s) => s.id === remembered)) {
      asked.current = remembered; // once per site, so a deleted one can't make it ask forever
      api.sites().then(setSites, (e: Error) => setError(e.message));
    }
  }, [remembered, sites]);
  const current = sites ? (sites.find((s) => s.id === remembered) ?? sites[0] ?? null) : null;
  return { siteId: current?.id ?? null, sites, error, role: current?.role ?? null };
}

/** What a role can do on a site (the server's access.py has the rules; this hides what it'd refuse). */
export function can(role: SiteRole | null) {
  const rank = { author: 1, editor: 2, manager: 3, owner: 4 }[role ?? 'author'] ?? 0;
  return {
    /** Settings, connections, email, domain, hooks, collections' setup, the section builder. */
    manage: role !== null && rank >= 3,
    /** Pages, menus, redirects, messages, publishing. */
    edit: role !== null && rank >= 2,
    /** Write posts. */
    write: role !== null,
  };
}
