/**
 * A page's or post's drafts and history (0.18): hold its changes back from publishing, see earlier
 * versions, and put one back. Versions are kept as you work (every ten minutes at most), each time
 * the site is published, and around a restore (so a restore can be undone too).
 */

import { useEffect, useState } from 'preact/hooks';
import { api, type HistoryKind, type Version } from '../api';
import { describe, Notice } from '../ui';

const REASONS: Record<Version['reason'], string> = {
  published: 'Published',
  edited: 'Saved while editing',
  restored: 'Restored',
  'before-restore': 'Before a restore',
};

function when(iso: string): string {
  const d = new Date(iso);
  const today = new Date().toDateString() === d.toDateString();
  return today
    ? `Today, ${d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })}`
    : d.toLocaleString(undefined, { day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit' });
}

export function HoldBack({ siteId, kind, id, live, hold, onChange }: {
  siteId: string; kind: HistoryKind; id: string; live: boolean; hold: boolean; onChange: (hold: boolean) => void;
}) {
  const [error, setError] = useState<string | null>(null);
  if (!live) return null;
  return (
    <>
      <label class="check">
        <input type="checkbox" checked={hold} onChange={(e) => {
          const next = e.currentTarget.checked;
          api.hold(siteId, kind, id, next).then(() => onChange(next), (err) => setError(describe(err)));
        }} />
        <span>Keep my changes as a draft
          <small class="muted">The site keeps the version that's live now until you publish {kind === 'pages' ? 'this page' : 'this post'} on purpose.</small>
        </span>
      </label>
      {error && <Notice tone="error">{error}</Notice>}
    </>
  );
}

export function History({ siteId, kind, id, reloadKey, onRestored, beforeRestore }: {
  siteId: string; kind: HistoryKind; id: string; reloadKey?: unknown; onRestored: () => void;
  /** Save anything still being typed first, so the restore isn't overwritten by it. */
  beforeRestore?: () => Promise<unknown>;
}) {
  const [open, setOpen] = useState(false);
  const [list, setList] = useState<Version[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!open) return;
    api.versions(siteId, kind, id).then(setList, (e) => setError(describe(e)));
  }, [open, siteId, kind, id, reloadKey]);
  const restore = async (v: Version) => {
    if (!confirm(`Go back to the version from ${when(v.at)}? What's there now is kept as a version too, so you can come back to it.`)) return;
    try {
      await beforeRestore?.();
      await api.restoreVersion(siteId, kind, id, v.id);
      setList(await api.versions(siteId, kind, id));
      onRestored();
    } catch (e) {
      setError(describe(e));
    }
  };
  return (
    <details class="history" onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)}>
      <summary>History</summary>
      {error && <Notice tone="error">{error}</Notice>}
      {open && !list && <p class="muted small">Loading…</p>}
      {list && list.length === 0 && <p class="muted small">No versions yet. They're kept as you work and each time you publish.</p>}
      {list && list.length > 0 && (
        <ol class="history__list">
          {list.map((v) => (
            <li key={v.id} class="history__item">
              <div>
                <span>{when(v.at)}</span>
                <small class="muted">
                  {REASONS[v.reason]}{v.by ? ` · ${v.by}` : ''}
                  {v.live && <span class="badge">Live</span>}
                  {v.current && <span class="badge">As it is now</span>}
                </small>
              </div>
              <div class="history__actions">
                <a class="link-btn small" href={api.versionUrl(siteId, kind, id, v.id)} target="_blank" rel="noopener">See it ↗</a>
                {!v.current && <button type="button" class="link-btn small" onClick={() => void restore(v)}>Restore</button>}
              </div>
            </li>
          ))}
        </ol>
      )}
    </details>
  );
}
