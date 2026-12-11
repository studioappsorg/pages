/**
 * Settings → Redirects (0.19): old addresses that send visitors on. Pages adds one whenever a
 * live page or post changes address; you can add your own (an old site's addresses, say).
 */

import { Pages } from '@studioapps/ui';
import { useEffect, useState } from 'preact/hooks';
import { api, type Redirect } from '../api';
import { describe, Notice } from '../ui';

export function RedirectsTab({ siteId }: { siteId: string }) {
  const [list, setList] = useState<Redirect[] | null>(null);
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const load = () => api.redirects(siteId).then(setList, (e) => setError(describe(e)));
  useEffect(() => { void load(); }, [siteId]);

  const add = async (e: Event) => {
    e.preventDefault();
    setError(null); setSaved(null);
    try {
      const r = await api.addRedirect(siteId, from, to);
      setSaved(r.shadowed ? `${r.from} is used by a page now, so the page shows instead until it moves.` : `${r.from} now goes to ${r.to}.`);
      setFrom(''); setTo('');
      await load();
    } catch (err) {
      setError(describe(err));
    }
  };
  const remove = async (r: Redirect) => {
    try { await api.removeRedirect(siteId, r.from); await load(); } catch (err) { setError(describe(err)); }
  };

  return (
    <div class="redirects">
      {error && <Notice tone="error">{error}</Notice>}
      {saved && <Notice tone="success">{saved}</Notice>}
      <div class="card">
        <h2>Redirects</h2>
        <p class="muted small">Old addresses that send visitors (and search engines) on to new ones. One is added for you whenever a
          published page or post changes its address. They go live when you publish.</p>
        <form class="redirect-form" onSubmit={(e) => void add(e)}>
          <label class="field"><span>Old address</span>
            <input value={from} required placeholder="/old-page" spellcheck={false} onInput={(e) => setFrom(e.currentTarget.value)} />
          </label>
          <label class="field"><span>Goes to</span>
            <input value={to} required placeholder="/new-page or https://…" spellcheck={false} onInput={(e) => setTo(e.currentTarget.value)} />
          </label>
          <button type="submit" class="btn btn--primary">Add</button>
        </form>
        {list && list.length === 0 && <p class="muted">No redirects yet.</p>}
        {list && list.length > 0 && (
          <Pages items={list} row={41} head={36}>
            {(shown) => (
          <table class="redirect-table">
            <thead><tr><th scope="col">Old address</th><th scope="col">Goes to</th><th scope="col">Added</th><th /></tr></thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.from}>
                  <td><code>{r.from}</code>{r.shadowed && <small class="muted"> · a page uses this now</small>}</td>
                  <td><code>{r.to}</code></td>
                  <td class="muted small">{r.kind === 'auto' ? 'When it moved' : 'By you'} · {new Date(r.at).toLocaleDateString()}</td>
                  <td><button type="button" class="link-btn small" onClick={() => void remove(r)}>Remove</button></td>
                </tr>
              ))}
            </tbody>
          </table>
            )}
          </Pages>
        )}
      </div>
    </div>
  );
}
