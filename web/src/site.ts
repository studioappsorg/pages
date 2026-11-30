/**
 * Which site the app is working on. The editor's address says (/pages/<site>/…); other screens
 * use the last one opened, or the first site.
 */

import { useEffect, useRef, useState } from 'preact/hooks';
import { api, type SiteSummary } from './api';
import { isString, setPref, usePref } from './prefs';

export function rememberSite(siteId: string): void {
  setPref('site', siteId);
}

export function useCurrentSite(): { siteId: string | null; sites: SiteSummary[] | null; error: string | null } {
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
  const siteId = sites ? (sites.find((s) => s.id === remembered)?.id ?? sites[0]?.id ?? null) : null;
  return { siteId, sites, error };
}
