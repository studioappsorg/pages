/**
 * Show advanced tools (0.40): each person's switch, at the bottom of the Manage menu. Off, Pages shows
 * what a site needs day to day. On, it also shows designing visually, the section library, and the
 * Settings tabs most sites never open. Nothing stops working either way.
 *
 * The server keeps the choice (server/studioapps/pages/tools.py); until there's one, it answers for
 * the site: on where the tools are already in use. The last answer is remembered here too, so the
 * screen is right from the start.
 */

import { useEffect } from 'preact/hooks';
import { api } from './api';
import { isBoolean, setPref, usePref } from './prefs';

const KEY = 'advanced';

export function useAdvanced(): boolean {
  return usePref<boolean>(KEY, false, isBoolean)[0];
}

/** Asks the server, once per site (the top bar does this). */
export function useAdvancedFrom(siteId: string | null): void {
  useEffect(() => {
    if (!siteId) return;
    let current = true;
    api.tools(siteId).then((t) => { if (current) setPref(KEY, t.advanced); }, () => undefined);
    return () => { current = false; };
  }, [siteId]);
}

export function setAdvanced(on: boolean): void {
  setPref(KEY, on);
  void api.setTools(on).catch(() => undefined);
}
