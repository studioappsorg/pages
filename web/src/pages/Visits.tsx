/**
 * Visits (0.24): how many people opened the published site, day by day, and its most-read pages.
 * Pages counts them itself as it serves the site, without cookies and without keeping anyone's
 * address. Detailed visits (0.26), for people who accept the site's cookie question, add where
 * they came from, their address for 30 days, the pages they went through and how long they stayed.
 */

import { useEffect, useState } from 'preact/hooks';
import { api, type DetailedSummary, type DetailedVisit, type Ranked, type VisitSummary } from '../api';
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
  useEffect(() => {
    if (!siteId) return;
    api.visits(siteId).then(setData, (e) => setError(describe(e)));
  }, [siteId]);

  const most = data ? Math.max(1, ...data.days.map((d) => d.visitors)) : 1;
  return (
    <main class="content content--wide">
      <header class="page-header">
        <div>
          <h1>Visits</h1>
          <p class="muted">People who opened your published site. The counts are kept without cookies; details only for visitors who accept the site's cookie.</p>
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
                {data.days.map((d) => (
                  <div key={d.day} class="visit-chart__bar" style={{ height: `${Math.round((d.visitors / most) * 100)}%` }}
                       title={`${dayName(d.day)}: ${d.visitors} visitor${d.visitors === 1 ? '' : 's'}, ${d.views} page${d.views === 1 ? '' : 's'} opened`} />
                ))}
              </section>
              <p class="muted small visit-chart__ends"><span>{dayName(data.days[0]!.day)}</span><span>Today</span></p>
              <h2>Most-read pages, last 30 days</h2>
              <table class="redirect-table visit-table">
                <thead><tr><th>Page</th><th class="num">Opened</th></tr></thead>
                <tbody>
                  {data.top.map((p) => (
                    <tr key={p.path}><td>{p.path}</td><td class="num">{number.format(p.views)}</td></tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
          {siteId && <Detailed siteId={siteId} summary={data.detailed} canForget={can(role).manage} />}
        </>
      )}
    </main>
  );
}

function RankedList({ title, rows }: { title: string; rows: Ranked[] }) {
  if (!rows.length) return null;
  return (
    <table class="redirect-table visit-table visit-ranked">
      <thead><tr><th>{title}</th><th class="num">Visits</th></tr></thead>
      <tbody>{rows.map((r) => <tr key={r.name}><td>{r.name}</td><td class="num">{number.format(r.visits)}</td></tr>)}</tbody>
    </table>
  );
}

function Detailed({ siteId, summary, canForget }: { siteId: string; summary: DetailedSummary; canForget: boolean }) {
  const [visits, setVisits] = useState<DetailedVisit[] | null>(null);
  const [more, setMore] = useState(false);
  const [open, setOpen] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const load = (before?: number) =>
    api.recentVisits(siteId, before).then((r) => {
      setVisits((old) => (before && old ? [...old, ...r.visits] : r.visits));
      setMore(r.more);
    }, (e) => setError(describe(e)));
  useEffect(() => { if (summary.on || summary.visits) void load(); }, [siteId]);

  if (!summary.on && !summary.visits) {
    return (
      <section class="visit-detailed">
        <h2>Detailed visits</h2>
        <p class="muted">Turn on Detailed visits in Settings → Publishing to see where visitors are, the pages each one went
          through and how long they stayed. Visitors are asked to accept a cookie first.</p>
      </section>
    );
  }
  const forget = async (v: DetailedVisit) => {
    if (!confirm('Delete everything recorded about this visitor, on every visit? This can\'t be undone.')) return;
    try {
      await api.forgetVisitor(siteId, v.visitor);
      setVisits((old) => (old ?? []).filter((x) => x.visitor !== v.visitor));
    } catch (e) { setError(describe(e)); }
  };
  return (
    <section class="visit-detailed">
      <h2>Detailed visits, last 30 days</h2>
      {!summary.on && <Notice tone="info">Detailed visits are turned off; what was recorded before stays until it expires.</Notice>}
      {error && <Notice tone="error">{error}</Notice>}
      <div class="visit-totals">
        <div class="visit-total"><span class="muted small">Visits</span><strong>{number.format(summary.visits)}</strong></div>
        <div class="visit-total"><span class="muted small">Visitors</span><strong>{number.format(summary.visitors)}</strong></div>
        <div class="visit-total"><span class="muted small">Average time on site</span><strong>{duration(summary.averageSeconds)}</strong></div>
        <div class="visit-total"><span class="muted small">Pages per visit</span><strong>{summary.pagesPerVisit}</strong></div>
      </div>
      <div class="visit-ranked-grid">
        <RankedList title="Places" rows={summary.cities} />
        <RankedList title="Countries" rows={summary.countries} />
        <RankedList title="Came from" rows={summary.referrers} />
        <RankedList title="Devices" rows={summary.devices.map((d) => ({ ...d, name: d.name[0]!.toUpperCase() + d.name.slice(1) }))} />
        <RankedList title="Browsers" rows={summary.browsers} />
      </div>
      <h2>Recent visits</h2>
      {visits && visits.length === 0 && <p class="muted">No detailed visits yet. They appear once someone accepts the cookie on the published site.</p>}
      {visits && visits.length > 0 && (
        <table class="redirect-table visit-recent">
          <thead><tr><th>When</th><th>Where</th><th>IP address</th><th class="num">Pages</th><th class="num">Time</th><th>Came from</th><th>Device</th><th /></tr></thead>
          <tbody>
            {visits.map((v) => [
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
      {more && visits && <button type="button" class="btn" onClick={() => void load(visits[visits.length - 1]!.id)}>Show older visits</button>}
      <p class="muted small visit-credit">IP addresses are kept 30 days, everything else 400. Locations: <a href="https://db-ip.com" target="_blank" rel="noopener">IP Geolocation by DB-IP</a>.</p>
    </section>
  );
}
