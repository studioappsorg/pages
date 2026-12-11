/**
 * Settings → Connections: APIs the site's sections may call. The key is kept on the server (and
 * encrypted); sections reach the API through the site's own address, only on the paths listed here.
 */

import { Modal } from '@studioapps/ui';
import { useEffect, useState } from 'preact/hooks';
import { api, type ApiConnection, type ApiOptions } from '../api';
import { describe, Notice } from '../ui';

const BLANK: ApiConnection & { key: string } = {
  name: '', baseUrl: '', auth: 'header', authName: 'X-API-Key', hasKey: false, paths: [], methods: ['GET'],
  cacheSeconds: 300, perMinute: 30, key: '',
};
const CACHE: [number, string][] = [[0, "Don't keep"], [60, '1 minute'], [300, '5 minutes'], [3600, '1 hour'], [86400, '1 day']];

export function ConnectionsTab({ siteId }: { siteId: string }) {
  const [list, setList] = useState<ApiConnection[] | null>(null);
  const [options, setOptions] = useState<ApiOptions | null>(null);
  const [editing, setEditing] = useState<(ApiConnection & { key: string; original?: string }) | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const load = () => api.connections(siteId).then((r) => { setList(r.connections); setOptions({ fetchOrigins: r.fetchOrigins, refresh: r.refresh }); },
                                                (e) => setError(describe(e)));
  useEffect(() => { void load(); }, [siteId]);
  if (!list || !options) return error ? <Notice tone="error">{error}</Notice> : null;

  const save = async () => {
    if (!editing) return;
    setError(null);
    const { original, ...value } = editing;
    try {
      if (original) await api.saveConnection(siteId, original, value);
      else await api.addConnection(siteId, value);
      setEditing(null); setSaved(`${value.name} is saved.`); void load();
    } catch (e) { setError(describe(e)); }
  };
  const remove = async (c: ApiConnection) => {
    if (!confirm(`Remove the ${c.name} connection? Sections that use it will show nothing until it's added again.`)) return;
    try { await api.deleteConnection(siteId, c.name); void load(); } catch (e) { setError(describe(e)); }
  };

  return (
    <div class="connections">
      {error && <Notice tone="error">{error}</Notice>}
      {saved && <Notice tone="success">{saved}</Notice>}
      <div class="card">
        <div class="connections__head">
          <div>
            <h2>Connections</h2>
            <p class="muted small">APIs your sections can call. The key stays on this server: pages ask through the site's own
              address, and only for the paths you list.</p>
          </div>
          {!editing && <button type="button" class="btn btn--primary" onClick={() => { setSaved(null); setEditing({ ...BLANK }); }}>Add a connection</button>}
        </div>
        {list.length === 0 && !editing && <p class="muted">No connections yet.</p>}
        <ul class="connection-list" role="list">
          {list.map((c) => (
            <li key={c.name} class="connection">
              <div>
                <strong>{c.name}</strong> <code class="small">{c.baseUrl}</code>
                <p class="muted small">
                  {c.auth === 'none' ? 'No key' : c.hasKey ? `Key sent as ${c.auth === 'bearer' ? 'a bearer token' : `${c.auth} ${c.authName}`}` : 'Key missing'}
                  {' · '}{c.paths.join(', ')}{' · '}{c.methods.join(', ')}
                </p>
              </div>
              <div class="actions">
                <button type="button" class="btn btn--small" onClick={() => setEditing({ ...c, key: '', original: c.name })}>Change</button>
                <button type="button" class="btn btn--small" onClick={() => void remove(c)}>Remove</button>
              </div>
            </li>
          ))}
        </ul>
        {editing && (
          <Modal title={editing.original ? `Connection: ${editing.original}` : 'New connection'} onClose={() => setEditing(null)}>
            <div class="ui-modal__body">
              <ConnectionForm value={editing} onChange={setEditing} onSave={() => void save()} onCancel={() => setEditing(null)} />
            </div>
          </Modal>
        )}
      </div>
      {list.length > 0 && <TryIt siteId={siteId} connections={list} />}
      <OptionsCard siteId={siteId} options={options} onSaved={setOptions} />
    </div>
  );
}

function ConnectionForm({ value, onChange, onSave, onCancel }: {
  value: ApiConnection & { key: string; original?: string };
  onChange: (v: ApiConnection & { key: string; original?: string }) => void; onSave: () => void; onCancel: () => void;
}) {
  const set = (patch: Partial<ApiConnection & { key: string }>) => onChange({ ...value, ...patch });
  return (
    <form class="connection-form" onSubmit={(e) => { e.preventDefault(); onSave(); }}>
      <div class="form-grid">
        <label class="field"><span>Name</span>
          <input value={value.name} required placeholder="ephemeris" onInput={(e) => set({ name: e.currentTarget.value })} />
          <small class="hint">How sections refer to it: a short lowercase word.</small>
        </label>
        <label class="field"><span>Address</span>
          <input value={value.baseUrl} required placeholder="https://api.example.com/v1" onInput={(e) => set({ baseUrl: e.currentTarget.value })} />
          {value.baseUrl.startsWith('http://') && <small class="hint">Not encrypted: fine for an API on this computer, not across the internet.</small>}
        </label>
        <label class="field"><span>The key is sent</span>
          <select value={value.auth} onChange={(e) => set({ auth: e.currentTarget.value as ApiConnection['auth'] })}>
            <option value="header">In a header</option>
            <option value="bearer">As a bearer token</option>
            <option value="query">In the address (?key=…)</option>
            <option value="none">No key needed</option>
          </select>
        </label>
        {(value.auth === 'header' || value.auth === 'query') && (
          <label class="field"><span>{value.auth === 'header' ? 'Header name' : 'Name in the address'}</span>
            <input value={value.authName} required placeholder={value.auth === 'header' ? 'X-API-Key' : 'key'}
                   onInput={(e) => set({ authName: e.currentTarget.value })} />
          </label>
        )}
        {value.auth !== 'none' && (
          <label class="field"><span>Key</span>
            <input type="password" autocomplete="new-password" value={value.key}
                   placeholder={value.hasKey ? 'Kept (type a new one to change it)' : 'The API key'}
                   onInput={(e) => set({ key: e.currentTarget.value })} />
          </label>
        )}
      </div>
      <label class="field"><span>Paths sections may call</span>
        <textarea rows={3} value={value.paths.join('\n')} placeholder={'/positions\n/chart/*'}
                  onInput={(e) => set({ paths: e.currentTarget.value.split('\n') })} />
        <small class="hint">One a line. <code>*</code> stands for one part of the path; <code>/**</code> at the end allows anything below.</small>
      </label>
      <div class="form-grid">
        <div class="field"><span>Ways to call</span>
          <label class="check"><input type="checkbox" checked disabled /> <span>Read (GET)</span></label>
          <label class="check"><input type="checkbox" checked={value.methods.includes('POST')}
                                      onChange={(e) => set({ methods: e.currentTarget.checked ? ['GET', 'POST'] : ['GET'] })} /> <span>Send (POST)</span></label>
        </div>
        <label class="field"><span>Keep answers for</span>
          <select value={value.cacheSeconds} onChange={(e) => set({ cacheSeconds: Number(e.currentTarget.value) })}>
            {CACHE.map(([s, l]) => <option key={s} value={s}>{l}</option>)}
          </select>
        </label>
        <label class="field"><span>Calls per visitor per minute</span>
          <input type="number" min={1} max={600} value={value.perMinute} onInput={(e) => set({ perMinute: Number(e.currentTarget.value) })} />
        </label>
      </div>
      <div class="actions">
        <button type="submit" class="btn btn--primary">Save connection</button>
        <button type="button" class="btn" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

function TryIt({ siteId, connections }: { siteId: string; connections: ApiConnection[] }) {
  const [name, setName] = useState(connections[0]!.name);
  const [path, setPath] = useState(connections[0]!.paths[0]?.replace(/\*+/g, '') ?? '/');
  const [query, setQuery] = useState('');
  const [result, setResult] = useState<string | null>(null);
  const run = async () => {
    try {
      const r = await api.tryConnection(siteId, name, path, query);
      setResult(r.error ? `${r.status}: ${r.error}` : `${r.status} ${r.type ?? ''}\n\n${pretty(r.body ?? '')}${r.truncated ? '\n…' : ''}`);
    } catch (e) { setResult(describe(e)); }
  };
  return (
    <div class="card">
      <h2>Try a call</h2>
      <p class="muted small">Asks the API as a section would. The key never appears in the answer.</p>
      <div class="try-row">
        <select aria-label="Connection" value={name} onChange={(e) => setName(e.currentTarget.value)}>
          {connections.map((c) => <option key={c.name} value={c.name}>{c.name}</option>)}
        </select>
        <input aria-label="Path" value={path} onInput={(e) => setPath(e.currentTarget.value)} />
        <input aria-label="Query" value={query} placeholder="date=2026-12-01" onInput={(e) => setQuery(e.currentTarget.value)} />
        <button type="button" class="btn" onClick={() => void run()}>Try</button>
      </div>
      {result !== null && <pre class="try-result">{result}</pre>}
    </div>
  );
}

function pretty(text: string): string {
  try { return JSON.stringify(JSON.parse(text), null, 2); } catch { return text; }
}

function OptionsCard({ siteId, options, onSaved }: { siteId: string; options: ApiOptions; onSaved: (o: ApiOptions) => void }) {
  const [origins, setOrigins] = useState(options.fetchOrigins.join('\n'));
  const [refresh, setRefresh] = useState(options.refresh);
  const [message, setMessage] = useState<string | null>(null);
  const save = async () => {
    try {
      const saved = await api.saveApiOptions(siteId, { fetchOrigins: origins.split('\n').filter((o) => o.trim()), refresh });
      onSaved(saved); setOrigins(saved.fetchOrigins.join('\n')); setMessage('Saved.');
    } catch (e) { setMessage(describe(e)); }
  };
  return (
    <div class="card">
      <h2>Pages and APIs</h2>
      <div class="form-grid">
        <label class="field"><span>Refresh what pages show from APIs</span>
          <select value={refresh} onChange={(e) => setRefresh(e.currentTarget.value as ApiOptions['refresh'])}>
            <option value="off">Only when I publish</option>
            <option value="hourly">Every hour</option>
            <option value="daily">Every day</option>
          </select>
          <small class="hint">Republishes the site on this schedule, for sections filled from an API.</small>
        </label>
        <label class="field"><span>Public APIs scripts may call directly</span>
          <textarea rows={3} value={origins} placeholder="https://api.example.com" onInput={(e) => setOrigins(e.currentTarget.value)} />
          <small class="hint">For APIs that need no key. One address a line, https only.</small>
        </label>
      </div>
      <div class="actions">
        <button type="button" class="btn btn--primary" onClick={() => void save()}>Save</button>
        <span class="muted small" role="status">{message}</span>
      </div>
    </div>
  );
}
