/**
 * Design: how the site looks, in one place, one tab at a time. Templates (the whole look),
 * Brand (colours, logo and fonts), Sections (the kinds of section pages can use, and their
 * layouts) and Media (pictures and files). Each tab has its own address: /design/templates, …
 */

import { useAdvanced } from '../advanced';
import type { ComponentChildren } from 'preact';
import { PageHeader, Tabs, type Tab } from '@studioapps/ui';
import { useEffect, useState } from 'preact/hooks';
import { api, type PageSummary } from '../api';
import { can, useCurrentSite } from '../site';
import { BrandTab } from './Settings';
import { LibraryScreen } from './Library';
import { Media } from './Media';
import { Templates } from './Templates';

/** Who sees which tab: the same rules as before Design brought them together (0.20). */
export const DESIGN_TABS: Array<{ href: string; label: string; needs: 'write' | 'edit' | 'manage'; advanced?: boolean }> = [
  { href: '/design/templates', label: 'Templates', needs: 'manage' },
  { href: '/design/brand', label: 'Brand', needs: 'manage' },
  { href: '/design/sections', label: 'Sections', needs: 'edit', advanced: true },
  { href: '/design/media', label: 'Media', needs: 'write' },
];

export function Design({ address }: { address: string }) {
  const { siteId, role } = useCurrentSite();
  const allowed = can(role);
  const advanced = useAdvanced();
  const [pages, setPages] = useState<PageSummary[]>([]);
  useEffect(() => {
    if (siteId) api.pages(siteId).then(setPages, () => setPages([]));
  }, [siteId]);
  const render: Record<string, () => ComponentChildren> = {
    '/design/templates': () => <Templates />,
    '/design/brand': () => siteId && <BrandTab siteId={siteId} pages={pages} />,
    '/design/sections': () => <LibraryScreen />,
    '/design/media': () => <Media />,
  };
  const tabs: Tab[] = DESIGN_TABS
    .filter((t) => allowed[t.needs] && (advanced || !t.advanced || address.split('?')[0] === t.href))
    .map((t) => [t.href, t.label, render[t.href]!]);
  return (
    <>
      <PageHeader title="Design" intro="How your site looks." />
      <Tabs label="Design" tabs={tabs} address={address} />
    </>
  );
}
