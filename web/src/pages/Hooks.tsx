/**
 * Settings → Hooks (0.20): addresses Pages tells when the site is published, a visitor sends a
 * message, or a page or post changes. Each message is signed with the hook's secret. Packs can
 * offer hooks ready to fill in (copying the site to a host, say).
 */

import { Modal, Pages } from '@studioapps/ui';
import { useEffect, useState } from 'preact/hooks';
import { api, type Hook, type HookEvent, type HookIn, type HookPreset } from '../api';
import { describe, Notice } from '../ui';

const EVENT_LABEL: Record<HookEvent, string> = {
  published: 'The site is published',
  message: 'A visitor sends a message',
  saved: 'A page or post changes',
};
const EVENT_HELP: Record<HookEvent, string> = {
  published: 'With a link to a zip of the published files, good for an hour: a script can copy the site to another host.',
  message: "With what they wrote, from a Contact form section.",
  saved: 'At most every ten minutes for each page or post, like its history.',
};

interface Draft extends HookIn { key: string; hasSecret?: boolean; last?: Hook['last']; presetName?: string | null; shownSecret?: string }

const fromHook = (h: Hook): Draft => ({
  key: h.id, id: h.id, name: h.name, event: h.event, url: h.url, active: h.active, preset: h.preset,
  hasSecret: h.hasSecret, last: h.last, presetName: h.presetName, shownSecret: h.secret,
});

export function HooksTab({ siteId }: { siteId: string }) {
  const [hooks, setHooks] = useState<Draft[] | null>(null);
  const [presets, setPresets] = useState<HookPreset[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [openKey, setOpenKey] = useState<string | null>(null);
  const openHook = hooks?.find((h) => h.key === openKey) ?? null;

  useEffect(() => {
    api.hooks(siteId).then((r) => { setHooks(r.hooks.map(fromHook)); setPresets(r.presets); }, (e) => setError(describe(e)));
  }, [siteId]);

  const edit = (key: string, change: Partial<Draft>) => {
    setHooks((list) => list?.map((h) => (h.key === key ? { ...h, ...change } : h)) ?? null);
    setDirty(true);
  };
  const add = (preset?: HookPreset) => {
    const key = `new-${Date.now()}`;
    setHooks([...(hooks ?? []), {
      key, name: preset?.name ?? '', event: preset?.event ?? 'published', url: preset?.url ?? '', active: true,
      preset: preset?.id ?? null, presetName: preset ? `${preset.name} (${preset.pack})` : null,
    }]);
    setDirty(true);
    setOpenKey(key); // straight into its details
  };
  const save = async () => {
    if (!hooks) return;
    setBusy(true); setError(null); setNote(null);
    try {
      const body: HookIn[] = hooks.map(({ id, name, event, url, secret, active, preset }) => ({
        id, name, event, url, active, preset, ...(secret ? { secret } : {}),
      }));
      const r = await api.saveHooks(siteId, body);
      setHooks(r.hooks.map(fromHook));
      setDirty(false);
      setNote(r.hooks.some((h) => h.secret) ? 'Saved. Copy the new secret now: it isn’t shown again.' : 'Saved.');
    } catch (e) {
      setError(describe(e));
    } finally {
      setBusy(false);
    }
  };
  const ping = async (h: Draft) => {
    if (!h.id) return;
    setError(null); setNote(null);
    try {
      const r = await api.tryHook(siteId, h.id);
      setNote(`${h.name}: ${r.message}`);
      const fresh = await api.hooks(siteId);
      setHooks(fresh.hooks.map(fromHook));
    } catch (e) {
      setError(describe(e));
    }
  };

  return (
    <div class="settings-stack">
      {error && <Notice tone="error">{error}</Notice>}
      {note && <Notice tone="success">{note}</Notice>}
      <div class="card">
        <h2>Hooks</h2>
        <p class="muted small">Other programs Pages tells when something happens on this site. Each gets a short JSON message, signed
          with its secret (<code>X-Pages-Signature: sha256=…</code>) so it can tell the message came from here.</p>
        {hooks && hooks.length === 0 && <p class="muted">No hooks yet.</p>}
        {hooks && hooks.length > 0 && (
          <Pages items={hooks} row={48} head={0}>
            {(shown) => (
              <ul class="row-list">
                {shown.map((h) => (
                  <li key={h.key}>
                    <button type="button" class="row-list__open" onClick={() => setOpenKey(h.key)}>
                      <strong>{h.name || 'New hook'}</strong>
                      <span class="muted small">{EVENT_LABEL[h.event]}</span>
                      <span class="row-list__value">
                        {h.shownSecret ? <>New secret, copy it now: <code class="hook__new-secret">{h.shownSecret}</code></>
                          : !h.active ? 'Off' : h.last ? (h.last.error ?? `Answered ${h.last.status}`) : 'Not called yet'}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Pages>
        )}
        {openHook && (() => {
          const h = openHook;
          return (
            <Modal title={h.name || 'New hook'} intro={h.presetName ? `From ${h.presetName}. Press Done, then Save hooks.` : 'Press Done, then Save hooks.'}
                   onClose={() => setOpenKey(null)}>
              <div class="ui-modal__body hook hook--modal">
            <div class="hook__grid">
                  <label class="field"><span>When</span>
                    <select value={h.event} onChange={(e) => edit(h.key, { event: e.currentTarget.value as HookEvent })}>
                      {(Object.keys(EVENT_LABEL) as HookEvent[]).map((ev) => <option key={ev} value={ev}>{EVENT_LABEL[ev]}</option>)}
                    </select>
                    <small class="muted">{EVENT_HELP[h.event]}</small>
                  </label>
                  <label class="field"><span>Name</span>
                    <input value={h.name} maxLength={80} placeholder="Copy to my host" onInput={(e) => edit(h.key, { name: e.currentTarget.value })} />
                  </label>
                  <label class="field hook__url"><span>Address</span>
                    <input value={h.url} required type="url" spellcheck={false} placeholder="https://…" onInput={(e) => edit(h.key, { url: e.currentTarget.value })} />
                  </label>
                  <label class="field"><span>Secret</span>
                    <input value={h.secret ?? ''} type="password" autocomplete="off" maxLength={200}
                           placeholder={h.hasSecret ? 'Kept (type to change it)' : 'Leave empty to have one made'}
                           onInput={(e) => edit(h.key, { secret: e.currentTarget.value })} />
                  </label>
                </div>
                {h.shownSecret && (
                  <p class="hook__secret">Its secret: <code>{h.shownSecret}</code> <small class="muted">Copy it into the program now; it isn't shown again.</small></p>
                )}
                <div class="hook__foot">
                  <label class="check"><input type="checkbox" checked={h.active} onChange={(e) => edit(h.key, { active: e.currentTarget.checked })} /><span>On</span></label>
                  <span class="muted small">
                    {h.last ? `Last: ${h.last.error ?? `answered ${h.last.status}`}, ${new Date(h.last.at).toLocaleString()}` : 'Not called yet'}
                  </span>
                  <span class="hook__actions">
                    {h.id && !dirty && <button type="button" class="btn btn--small" onClick={() => void ping(h)}>Send a test</button>}
                    <button type="button" class="link-btn small" onClick={() => { setHooks((hooks ?? []).filter((x) => x.key !== h.key)); setDirty(true); setOpenKey(null); }}>Remove</button>
                  </span>
                </div>
              </div>
              <div class="ui-modal__foot"><button type="button" class="btn btn--primary" onClick={() => setOpenKey(null)}>Done</button></div>
            </Modal>
          );
        })()}
        <div class="actions">
          <button type="button" class="btn" onClick={() => add()}>Add a hook</button>
          {presets.map((p) => (
            <button key={p.id} type="button" class="btn" title={p.description} onClick={() => add(p)}>Add: {p.name}</button>
          ))}
          <button type="button" class="btn btn--primary" disabled={busy || !dirty} onClick={() => void save()}>{busy ? 'Saving…' : 'Save hooks'}</button>
        </div>
      </div>
    </div>
  );
}
