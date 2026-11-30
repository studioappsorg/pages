/**
 * Which site the app is working on. The editor's address says (/pages/<site>/…); other screens
 * use the last one opened, or the first site.
 */

import { useEffect, useState } from 'preact/hooks';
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
  const siteId = sites ? (sites.find((s) => s.id === remembered)?.id ?? sites[0]?.id ?? null) : null;
  return { siteId, sites, error };
}
