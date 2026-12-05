/**
 * Visits (0.24): how many people opened the published site, day by day, and its most-read pages.
 * Pages counts them itself as it serves the site, without cookies and without keeping anyone's
 * address, so there's nothing to set up and no notice to add.
 */

import { useEffect, useState } from 'preact/hooks';
import { api, type VisitSummary } from '../api';
import { useCurrentSite } from '../site';
import { describe, Notice } from '../ui';

const number = new Intl.NumberFormat();
const dayName = (iso: string) => new Date(`${iso}T00:00:00Z`).toLocaleDateString(undefined, { day: 'numeric', month: 'short', timeZone: 'UTC' });

export function Visits() {
  const { siteId, error: siteError } = useCurrentSite();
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
          <p class="muted">People who opened your published site. Counted without cookies, and nobody's address is kept.</p>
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
        </>
      )}
    </main>
  );
}
