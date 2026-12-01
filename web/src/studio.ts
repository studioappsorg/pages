/**
 * Behind StudioHub the server serves Pages under a base path (e.g. /pages) and says so
 * in `window.__STUDIO__`. On its own, Pages is at the root and this is empty.
 */

interface StudioInfo {
  base: string;
  hub: boolean;
}

const info = (window as unknown as { __STUDIO__?: StudioInfo }).__STUDIO__;

/** Where the app lives: "" on its own, "/pages" behind StudioHub. */
export const BASE: string = info?.base ?? '';

/** True behind StudioHub: it signs people in and manages who can use the app. */
export const HUB: boolean = info?.hub ?? false;

/** The in-app path ("/pages") of a real address ("/pages/pages"). */
export function appPath(pathname: string): string {
  if (!BASE) return pathname;
  if (pathname === BASE) return '/';
  return pathname.startsWith(`${BASE}/`) ? pathname.slice(BASE.length) : pathname;
}
