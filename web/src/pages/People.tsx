/**
 * Settings → People (0.20): who works on this site and as what, and (for owners) everyone who can
 * sign in. Owners can do everything on every site; others are given sites as a manager, editor or
 * author. Behind StudioHub, people come from the hub; their sites and roles here are given here.
 */

import { Modal, Pages } from '@studioapps/ui';
import { useEffect, useState } from 'preact/hooks';
import { api, type Member, type Person, type SiteRole } from '../api';
import { useSession } from '../session';
import { HUB } from '../studio';
import { describe, Notice } from '../ui';

const ROLE_HELP: Record<SiteRole, string> = {
  owner: 'Everything, on every site.',
  manager: 'Everything on this site: its settings, connections, email, hooks and people.',
  editor: 'Pages, posts, media, menus, redirects and messages, and publishing.',
  author: 'Writes posts and uploads images. Their own posts only; an editor publishes them.',
};
type Given = Exclude<SiteRole, 'owner'>;

export function PeopleTab({ siteId }: { siteId: string }) {
  const { user } = useSession();
  const [members, setMembers] = useState<Member[] | null>(null);
  const [you, setYou] = useState<SiteRole | null>(null);
  const [everyone, setEveryone] = useState<Person[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [adding, setAdding] = useState({ person: '', role: 'editor' as Given });
  const [open, setOpen] = useState<'add' | 'everyone' | null>(null);
  const manage = you === 'owner' || you === 'manager';

  const load = () => {
    api.members(siteId).then((r) => { setMembers(r.members); setYou(r.you); }, (e) => setError(describe(e)));
  };
  useEffect(load, [siteId]);
  useEffect(() => {
    if (manage) api.people().then(setEveryone, () => setEveryone([]));
  }, [manage, siteId]);

  const act = async (what: () => Promise<unknown>, done: string) => {
    setError(null); setSaved(null);
    try { await what(); setSaved(done); load(); if (user.role === 'owner') setEveryone(await api.people()); }
    catch (e) { setError(describe(e)); }
  };
  const nameOf = (p: { name: string; email: string }) => p.name || p.email;
  const onSite = new Set((members ?? []).map((m) => m.id));
  const candidates = (everyone ?? []).filter((p) => p.role === 'user' && p.active !== false && !onSite.has(p.id));

  const owner = user.role === 'owner';
  return (
    <div class="settings-stack">
      {error && <Notice tone="error">{error}</Notice>}
      {saved && <Notice tone="success">{saved}</Notice>}
      <div class="page-header people-head">
        <p class="muted small">Who works on this site. Owners can do everything, on every site; everyone else sees only the sites they've been given.</p>
        <div class="page-header__actions">
          {manage && <button type="button" class="btn btn--primary" onClick={() => setOpen('add')}>Give this site to someone</button>}
          {owner && <button type="button" class="btn" onClick={() => setOpen('everyone')}>Everyone who can sign in</button>}
        </div>
      </div>
      {members && (
        <Pages items={members} row={45} head={40}>
          {(shown) => (
            <table class="people-table">
              <thead><tr><th scope="col">Person</th><th scope="col">Role</th><th /></tr></thead>
              <tbody>
              {shown.map((m) => (
                <tr key={m.id}>
                  <td>{nameOf(m)}{m.name && <small class="muted"> · {m.email}</small>}{m.id === user.id && <small class="muted"> (you)</small>}</td>
                  <td>
                    {manage && m.role !== 'owner' && m.id !== user.id ? (
                      <select aria-label={`${nameOf(m)}'s role`} value={m.role}
                              onChange={(e) => void act(() => api.giveSite(siteId, m.id, e.currentTarget.value as Given), `${nameOf(m)} is now ${e.currentTarget.value === 'author' ? 'an' : 'a'} ${e.currentTarget.value}.`)}>
                        <option value="manager">Manager</option>
                        <option value="editor">Editor</option>
                        <option value="author">Author</option>
                      </select>
                    ) : <span title={ROLE_HELP[m.role]}>{m.role[0]!.toUpperCase() + m.role.slice(1)}</span>}
                  </td>
                  <td>{manage && m.role !== 'owner' && m.id !== user.id && (
                    <button type="button" class="link-btn small"
                            onClick={() => void act(() => api.takeSiteAway(siteId, m.id), `${nameOf(m)} no longer works on this site.`)}>Remove</button>
                  )}</td>
                </tr>
              ))}
              </tbody>
            </table>
          )}
        </Pages>
      )}
      {open === 'add' && (
        <Modal title="Give this site to someone" onClose={() => setOpen(null)}
               intro="They'll see this site when they sign in, and can do what their role allows.">
          <div class="ui-modal__body part-modal">
        {manage && everyone && candidates.length === 0 && (
          <p class="muted small people-none">Everyone who can sign in already works on this site.{user.role === 'owner' && !HUB ? ' Add them under Everyone who can sign in first.' : ''}</p>
        )}
        {manage && candidates.length > 0 && (
          <form class="people-add" onSubmit={(e) => {
            e.preventDefault();
            const p = candidates.find((c) => c.id === adding.person);
            if (p) void act(() => api.giveSite(siteId, p.id, adding.role), `${nameOf(p)} can now work on this site.`).then(() => setOpen(null));
          }}>
            <label class="field"><span>Give this site to</span>
              <select value={adding.person} required onChange={(e) => setAdding({ ...adding, person: e.currentTarget.value })}>
                <option value="">Choose someone…</option>
                {candidates.map((p) => <option key={p.id} value={p.id}>{nameOf(p)}{p.name ? ` (${p.email})` : ''}</option>)}
              </select>
            </label>
            <label class="field"><span>As</span>
              <select value={adding.role} onChange={(e) => setAdding({ ...adding, role: e.currentTarget.value as Given })}>
                <option value="manager">Manager</option>
                <option value="editor">Editor</option>
                <option value="author">Author</option>
              </select>
            </label>
            <button type="submit" class="btn btn--primary" disabled={!adding.person}>Add</button>
          </form>
        )}
        <dl class="role-help">
          {(['manager', 'editor', 'author'] as const).map((r) => (
            <div key={r}><dt>{r[0]!.toUpperCase() + r.slice(1)}</dt><dd>{ROLE_HELP[r]}</dd></div>
          ))}
        </dl>
          </div>
        </Modal>
      )}
      {open === 'everyone' && everyone && (
        <Modal title="Everyone who can sign in" onClose={() => setOpen(null)}>
          <div class="ui-modal__body part-modal">
            <Everyone people={everyone} onChanged={setEveryone} meId={user.id} />
          </div>
        </Modal>
      )}
    </div>
  );
}

/** Owners: everyone who can sign in to this install, and adding someone (not behind StudioHub). */
function Everyone({ people, onChanged, meId }: { people: Person[]; onChanged: (p: Person[]) => void; meId: string }) {
  const [form, setForm] = useState({ name: '', email: '', password: '', role: 'user' as 'owner' | 'user' });
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const act = async (what: () => Promise<unknown>, done: string) => {
    setError(null); setSaved(null);
    try { await what(); setSaved(done); onChanged(await api.people()); } catch (e) { setError(describe(e)); }
  };
  return (
    <div class="card">
      <h2>Everyone who can sign in</h2>
      {HUB
        ? <p class="muted small">People come from StudioHub: add them there, then give them sites here.</p>
        : <p class="muted small">Add people here, then give them sites on each site's People tab. They sign in with the email and password you set, and can change the password later.</p>}
      {error && <Notice tone="error">{error}</Notice>}
      {saved && <Notice tone="success">{saved}</Notice>}
      <Pages items={people} row={45} head={40}>
        {(shown) => (
      <table class="people-table">
        <thead><tr><th scope="col">Person</th><th scope="col">Sites</th><th scope="col">Owner</th><th /></tr></thead>
        <tbody>
          {shown.map((p) => (
            <tr key={p.id} class={p.active === false ? 'is-off' : ''}>
              <td>{p.name || p.email}{p.name && <small class="muted"> · {p.email}</small>}{p.active === false && <small class="muted"> · access removed</small>}</td>
              <td class="small">{p.role === 'owner' ? 'All' : (p.sites ?? []).map((s) => `${s.name} (${s.role})`).join(', ') || <span class="muted">None yet</span>}</td>
              <td>
                <input type="checkbox" aria-label={`${p.name || p.email} is an owner`} checked={p.role === 'owner'} disabled={HUB || p.id === meId}
                       onChange={(e) => void act(() => api.changePerson(p.id, { role: e.currentTarget.checked ? 'owner' : 'user' }),
                         e.currentTarget.checked ? `${p.name || p.email} is now an owner.` : `${p.name || p.email} is no longer an owner.`)} />
              </td>
              <td>{!HUB && p.id !== meId && (
                <button type="button" class="link-btn small" onClick={() => {
                  if (confirm(`Remove ${p.name || p.email}? They won't be able to sign in.`)) {
                    void act(() => api.removePerson(p.id), `${p.name || p.email} was removed.`);
                  }
                }}>Remove</button>
              )}</td>
            </tr>
          ))}
        </tbody>
      </table>
        )}
      </Pages>
      {!HUB && (
        <form class="people-new" onSubmit={(e) => {
          e.preventDefault();
          void act(async () => {
            await api.addPerson(form);
            setForm({ name: '', email: '', password: '', role: 'user' });
          }, `${form.name || form.email} can now sign in.`);
        }}>
          <h3>Add someone</h3>
          <label class="field"><span>Name</span><input value={form.name} maxLength={120} onInput={(e) => setForm({ ...form, name: e.currentTarget.value })} /></label>
          <label class="field"><span>Email</span><input type="email" required value={form.email} autocomplete="off" onInput={(e) => setForm({ ...form, email: e.currentTarget.value })} /></label>
          <label class="field"><span>Password</span><input type="password" required minLength={10} value={form.password} autocomplete="new-password" onInput={(e) => setForm({ ...form, password: e.currentTarget.value })} />
            <small class="muted">At least 10 characters. Give it to them yourself.</small></label>
          <label class="check"><input type="checkbox" checked={form.role === 'owner'} onChange={(e) => setForm({ ...form, role: e.currentTarget.checked ? 'owner' : 'user' })} />
            <span>An owner <small class="muted">Everything, on every site, and the install's people, templates and packs.</small></span></label>
          <p><button type="submit" class="btn btn--primary">Add</button></p>
        </form>
      )}
    </div>
  );
}
