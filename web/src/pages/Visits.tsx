/**
 * Visits (0.24): how many people opened the published site, day by day, and its most-read pages.
 * Pages counts them itself as it serves the site, without cookies and without keeping anyone's
 * address. Detailed visits (0.26), for people who accept the site's cookie question, add where
 * they came from, their address for 30 days, the pages they went through and how long they stayed.
 */

import type { ComponentChildren } from 'preact';
import { Modal, Pages } from '@studioapps/ui';
import { useEffect, useState } from 'preact/hooks';
import { api, type DetailedVisit, type Ranked, type VisitSummary } from '../api';
import { navigate } from '../router';
import { can, useCurrentSite } from '../site';
import { describe, Notice } from '../ui';

const number = new Intl.NumberFormat();
const dayName = (iso: string) => new Date(`${iso}T00:00:00Z`).toLocaleDateString(undefined, { day: 'numeric', month: 'short', timeZone: 'UTC' });

const duration = (seconds: number) => {
  if (seconds < 60) return `${seconds}s`;
  const m = Math.floor(seconds / 60), h = Math.floor(m / 60);
  return h ? `${h}h ${m % 60}m` : `${m}m ${String(seconds % 60).padStart(2, '0')}s`;
};
const when = (iso: string) => new Date(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
const where = (v: DetailedVisit) => [v.city, v.region, v.country].filter(Boolean).join(', ') || 'Unknown';

export function Visits() {
  const { siteId, error: siteError, role } = useCurrentSite();
  const [data, setData] = useState<VisitSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<Detail | null>(null);
  useEffect(() => {
    if (!siteId) return;
    api.visits(siteId).then(setData, (e) => setError(describe(e)));
  }, [siteId]);

  const most = data ? Math.max(1, ...data.days.map((d) => d.visitors)) : 1;
  const d = data?.detailed;
  // At a glance: the totals, the last 30 days and the top pages. Everything else is one press
  // away, in a pop-up, so the report fits the window (0.29).
  return (
    <div class="screen visits">
      <header class="page-header">
        <div>
          <h1>Visits</h1>
          <p class="muted">People who opened your published site, counted without cookies. Details only for visitors who accept the site's cookie.</p>
        </div>
      </header>
      {(error || siteError) && <Notice tone="error">{error || siteError}</Notice>}
      {data && (
        <>
          <div class="visit-totals">
            <div class="visit-total"><span class="muted small">Visitors, last 7 days</span><strong>{number.format(data.week.visitors)}</strong></div>
            <div class="visit-total"><span class="muted small">Pages opened, last 7 days</span><strong>{number.format(data.week.views)}</strong></div>
            <div class="visit-total"><span class="muted small">Visitors, last 30 days</span><strong>{number.format(data.month.visitors)}</strong></div>
            <div class="visit-total"><span class="muted small">Pages opened, last 30 days</span><strong>{number.format(data.month.views)}</strong></div>
          </div>
          {data.month.views === 0 ? (
            <div class="empty">
              <h2>No visits yet</h2>
              <p>Visits are counted once the site is published at its own address.</p>
            </div>
          ) : (
            <>
              <section class="visit-chart" aria-label="Visitors each day, last 30 days">
                {data.days.map((day) => (
                  <div key={day.day} class="visit-chart__bar" style={{ height: `${Math.round((day.visitors / most) * 100)}%` }}
                       title={`${dayName(day.day)}: ${day.visitors} visitor${day.visitors === 1 ? '' : 's'}, ${day.views} page${day.views === 1 ? '' : 's'} opened`} />
                ))}
              </section>
              <p class="muted small visit-chart__ends"><span>{dayName(data.days[0]!.day)}</span><span>Today</span></p>
              <div class="visits__below">
                <section>
                  <div class="visits__title">
                    <h2>Most-read pages</h2>
                    {data.top.length > TOP && <button type="button" class="btn btn--small" onClick={() => setOpen('pages')}>All {data.top.length}</button>}
                  </div>
                  <table class="redirect-table visit-table">
                    <tbody>{data.top.slice(0, TOP).map((p) => <tr key={p.path}><td>{p.path}</td><td class="num">{number.format(p.views)}</td></tr>)}</tbody>
                  </table>
                </section>
                <section>
                  <div class="visits__title"><h2>Detailed visits</h2></div>
                  {d && !d.on && !d.visits ? (
                    <div class="visit-detailed-off">
                      <p class="muted small">See where visitors are, the pages each one went through and how long they stayed. Visitors are asked to accept a cookie first.</p>
                      {can(role).manage && <button type="button" class="btn btn--small" onClick={() => navigate('/settings/site')}>Turn on under Site</button>}
                    </div>
                  ) : d && (
                    <>
                      {!d.on && <p class="muted small">Turned off; what was recorded before stays until it expires.</p>}
                      <p class="visit-detailed-line">
                        <span><strong>{number.format(d.visits)}</strong> visits</span>
                        <span><strong>{number.format(d.visitors)}</strong> visitors</span>
                        <span><strong>{duration(d.averageSeconds)}</strong> on the site</span>
                        <span><strong>{d.pagesPerVisit}</strong> pages each</span>
                      </p>
                      <div class="visit-buttons">
                        <button type="button" class="btn btn--small" onClick={() => setOpen('places')}>Where they are</button>
                        <button type="button" class="btn btn--small" onClick={() => setOpen('from')}>Where they came from</button>
                        <button type="button" class="btn btn--small" onClick={() => setOpen('devices')}>Devices and browsers</button>
                        <button type="button" class="btn btn--small btn--primary" onClick={() => setOpen('recent')}>Recent visits</button>
                      </div>
                    </>
                  )}
                </section>
              </div>
            </>
          )}
        </>
      )}
      {open && data && (
        <Modal title={DETAIL_TITLE[open]} onClose={() => setOpen(null)}
               intro={open === 'recent' ? 'IP addresses are kept 30 days, everything else 400.' : open === 'pages' ? 'Pages opened in the last 30 days.' : 'Detailed visits, last 30 days.'}>
          <div class={`ui-modal__body visit-modal visit-modal--${open}`}>
            {open === 'pages' && <RankedList title="Page" unit="Opened" rows={data.top.map((p) => ({ name: p.path, visits: p.views }))} />}
            {open === 'places' && d && <Pair><RankedList title="Places" rows={d.cities} /><RankedList title="Countries" rows={d.countries} /></Pair>}
            {open === 'from' && d && <RankedList title="Came from" rows={d.referrers} />}
            {open === 'devices' && d && (
              <Pair>
                <RankedList title="Devices" rows={d.devices.map((x) => ({ ...x, name: x.name[0]!.toUpperCase() + x.name.slice(1) }))} />
                <RankedList title="Browsers" rows={d.browsers} />
              </Pair>
            )}
            {open === 'recent' && siteId && <RecentVisits siteId={siteId} canForget={can(role).manage} />}
            {open !== 'pages' && open !== 'recent' && (
              <p class="muted small visit-credit">Locations: <a href="https://db-ip.com" target="_blank" rel="noopener">IP Geolocation by DB-IP</a>.</p>
            )}
          </div>
        </Modal>
      )}
    </div>
  );
}

const TOP = 5;
type Detail = 'pages' | 'places' | 'from' | 'devices' | 'recent';
const DETAIL_TITLE: Record<Detail, string> = {
  pages: 'Most-read pages', places: 'Where they are', from: 'Where they came from', devices: 'Devices and browsers', recent: 'Recent visits',
};

function Pair({ children }: { children: ComponentChildren }) {
  return <div class="visit-ranked-grid">{children}</div>;
}

function RankedList({ title, rows, unit = 'Visits' }: { title: string; rows: Ranked[]; unit?: string }) {
  if (!rows.length) return <p class="muted small">Nothing recorded yet.</p>;
  return (
    <Pages items={rows} row={37} head={36}>
      {(shown) => (
        <table class="redirect-table visit-table visit-ranked">
          <thead><tr><th>{title}</th><th class="num">{unit}</th></tr></thead>
          <tbody>{shown.map((r) => <tr key={r.name}><td>{r.name}</td><td class="num">{number.format(r.visits)}</td></tr>)}</tbody>
        </table>
      )}
    </Pages>
  );
}

function RecentVisits({ siteId, canForget }: { siteId: string; canForget: boolean }) {
  const [visits, setVisits] = useState<DetailedVisit[] | null>(null);
  const [more, setMore] = useState(false);
  const [open, setOpen] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = (before?: number) =>
    api.recentVisits(siteId, before).then((r) => {
      setVisits((old) => (before && old ? [...old, ...r.visits] : r.visits));
      setMore(r.more);
    }, (e) => setError(describe(e)));
  useEffect(() => { void load(); }, [siteId]);
  const forget = async (v: DetailedVisit) => {
    if (!confirm('Delete everything recorded about this visitor, on every visit? This can\'t be undone.')) return;
    try {
      await api.forgetVisitor(siteId, v.visitor);
      setVisits((old) => (old ?? []).filter((x) => x.visitor !== v.visitor));
    } catch (e) { setError(describe(e)); }
  };
  return (
    <>
      {error && <Notice tone="error">{error}</Notice>}
      {visits && visits.length === 0 && <p class="muted">No detailed visits yet. They appear once someone accepts the cookie on the published site.</p>}
      {visits && visits.length > 0 && (
        <Pages items={visits} row={41} head={36}>
          {(shown) => (
        <table class="redirect-table visit-recent">
          <thead><tr><th>When</th><th>Where</th><th>IP address</th><th class="num">Pages</th><th class="num">Time</th><th>Came from</th><th>Device</th><th /></tr></thead>
          <tbody>
            {shown.map((v) => [
              <tr key={v.id} class={open === v.id ? 'is-open' : ''}>
                <td>{when(v.startedAt)}{v.returning && <span class="muted small"> · returning</span>}</td>
                <td>{where(v)}</td>
                <td class="mono">{v.ip ?? <span class="muted small">removed after 30 days</span>}</td>
                <td class="num">{v.pages}</td>
                <td class="num">{duration(v.seconds)}</td>
                <td>{v.referrer || <span class="muted">—</span>}</td>
                <td>{v.browser}, {v.os}</td>
                <td class="visit-recent__actions">
                  <button type="button" class="btn btn--small" aria-expanded={open === v.id}
                          onClick={() => setOpen(open === v.id ? null : v.id)}>{open === v.id ? 'Hide pages' : 'Pages'}</button>
                </td>
              </tr>,
              open === v.id && (
                <tr key={`${v.id}-journey`} class="visit-journey-row">
                  <td colSpan={8}>
                    <ol class="visit-journey">
                      {v.journey.map((p, i) => (
                        <li key={i}><span class="mono">{p.path}</span>{p.title && <span class="muted"> {p.title}</span>}
                          <span class="muted small"> · {duration(p.seconds)}</span></li>
                      ))}
                    </ol>
                    {canForget && <button type="button" class="btn btn--small btn--danger" onClick={() => void forget(v)}>Forget this visitor</button>}
                  </td>
                </tr>
              ),
            ])}
          </tbody>
        </table>
          )}
        </Pages>
      )}
      {more && visits && <button type="button" class="btn" onClick={() => void load(visits[visits.length - 1]!.id)}>Show older visits</button>}
    </>
  );
}
