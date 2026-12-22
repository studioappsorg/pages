/** Owner (0.38), on Pages' own install: everyone who can sign in, what's happened, the business's
 * look, the mail server and the emails' wording, set out as AstrologyStudio's and Inbox's Owner
 * areas are. Behind StudioHub these are the hub's. */

import { Badge, Button, Card, CopyText, Field, formatDate, Modal, Notice, PageHeader, Pages, Select, ServerPages, Tabs } from '@studioapps/ui';
import { useState } from 'preact/hooks';
import { api, call, upload, type Person, type SiteRole } from '../api';
import { CHANGED } from '../parts';
import { Link } from '../router';
import { useSession } from '../session';
import { useCurrentSite } from '../site';
import { describe, useAction, useLoad, type Loaded } from '../ui';
import { EmailDesigns } from './EmailDesigns';

export function Owner({ address }: { address: string }) {
  return (
    <>
      <PageHeader title="Owner" intro="For everyone and every site here." />
      <Tabs label="Owner" address={address} tabs={[
        ['/owner/people', 'People', () => <People />],
        ['/owner/activity', 'Activity', () => <Activity />],
        ['/owner/business', 'Business', () => <BusinessTab />],
        ['/owner/email', 'Email', () => <Sending />],
        ['/owner/designs', 'Email designs', () => <EmailDesigns />],
      ]} />
    </>
  );
}

const nameOf = (p: { name: string; email: string }) => p.name || p.email;

// ---------------------------------------------------------------------------- People

interface Invite { name: string; invite_url: string; invite_sent: boolean }

function People() {
  const { user } = useSession();
  const [people, reload] = useLoad(() => api.people(), []);
  const [adding, setAdding] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [link, setLink] = useState<Invite | null>(null);
  if (people.state === 'error') return <Notice tone="error">{people.error}</Notice>;
  if (people.state !== 'ready') return null;
  const person = people.data.find((p) => p.id === open);
  return (
    <>
      <div class="page-header people-head">
        <p class="muted small">Everyone who can sign in. Owners have every site; everyone else has the sites they've been given. Click someone to change them.</p>
        <div class="page-header__actions"><Button variant="primary" onClick={() => setAdding(true)}>Add a person</Button></div>
      </div>
      <Pages items={people.data} row={45} head={40}>
        {(shown) => (
          <table class="people-table">
            <thead><tr><th scope="col">Name</th><th scope="col">Signs in with</th><th scope="col">Sites</th></tr></thead>
            <tbody>
              {shown.map((p) => (
                <tr key={p.id}>
                  <td><button type="button" class="link-btn" aria-haspopup="dialog" onClick={() => setOpen(p.id)}>{nameOf(p)}</button>
                    {p.id === user.id && <small class="muted"> (you)</small>}
                    {p.invited && <> <Badge tone="warning">Invited</Badge></>}{p.twoStep && <> <Badge tone="success">Two-step</Badge></>}</td>
                  <td>{p.email}</td>
                  <td class="small">{p.role === 'owner' ? <Badge tone="accent">Owner</Badge>
                    : (p.sites ?? []).map((s) => `${s.name} (${s.role})`).join(', ') || <span class="muted">None yet</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Pages>
      {adding && <AddPerson onClose={(sent) => { setAdding(false); if (sent) setLink(sent); reload(); }} />}
      {person && <PersonBox person={person} me={person.id === user.id} onChanged={reload} onClose={() => setOpen(null)}
                            onLink={(sent) => { setOpen(null); setLink(sent); }} />}
      {link && <InviteSent invite={link} onClose={() => setLink(null)} />}
    </>
  );
}

function AddPerson({ onClose }: { onClose: (sent?: Invite) => void }) {
  const { sites, siteId } = useCurrentSite();
  const [sending] = useLoad(() => call<SendingSettings>('/install/sending'), []);
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [how, setHow] = useState<'invite' | 'password'>('invite');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState<string>('editor');
  const [chosen, setSite] = useState<string | null>(null);
  const site = chosen ?? siteId ?? '';
  const [busy, error, run] = useAction();
  return (
    <Modal title="Add a person" onClose={() => onClose()}>
      <form class="ui-modal__form" onSubmit={(e) => {
        e.preventDefault();
        void run(async () => {
          const owner = role === 'owner';
          const made = await call<Person & Partial<Invite>>('/people', 'POST', {
            name, email, role: owner ? 'owner' : 'user',
            ...(owner || !site ? {} : { site, site_role: role }), ...(how === 'password' ? { password } : {}),
          });
          onClose(made.invite_url ? { name: nameOf(made), invite_url: made.invite_url, invite_sent: Boolean(made.invite_sent) } : undefined);
        });
      }}>
        <div class="ui-modal__body modal-form">
          <div class="form-grid">
            <Field label="Name" value={name} onValue={setName} autoComplete="off" />
            <Field label="Email" type="email" value={email} onValue={setEmail} autoComplete="off" required />
            <Select label="What they can do" value={role} onValue={setRole}
                    options={[['author', 'Author: writes posts'], ['editor', 'Editor: changes and publishes pages'], ['manager', 'Manager: everything on the site'], ['owner', 'Owner: everything, on every site']]} />
            {role !== 'owner' && (
              <Select label="Site" value={site} onValue={setSite} options={[...(sites ?? []).map((s) => [s.id, s.name] as [string, string]), ['', 'None yet']]} />
            )}
          </div>
          <fieldset class="choice">
            <legend>How they start</legend>
            <label class="check"><input type="radio" name="how" checked={how === 'invite'} onChange={() => setHow('invite')} /> <span>Email them an invitation: they choose their own password</span></label>
            <label class="check"><input type="radio" name="how" checked={how === 'password'} onChange={() => setHow('password')} /> <span>Choose a starting password and tell them</span></label>
          </fieldset>
          {how === 'invite' && sending.state === 'ready' && !sending.data.configured && (
            <p class="muted small">Email isn't set up yet, so you'll get the link to pass on.</p>
          )}
          {how === 'password' && (
            <Field label="Starting password" type="password" value={password} onValue={setPassword} autoComplete="new-password" required
                   hint="At least 10 characters. They can change it in My settings, by pressing their name." />
          )}
          {error && <Notice tone="error">{error}</Notice>}
        </div>
        <div class="ui-modal__foot"><Button variant="primary" type="submit" busy={busy}>{how === 'invite' ? 'Add and invite' : 'Add'}</Button></div>
      </form>
    </Modal>
  );
}

function InviteSent({ invite, onClose }: { invite: Invite; onClose: () => void }) {
  return (
    <Modal title={invite.invite_sent ? `Invitation sent to ${invite.name}` : `Send ${invite.name} this link`} onClose={onClose}>
      <div class="ui-modal__body">
        {invite.invite_sent
          ? <p>They'll get an email with a link to choose their password. It works once, for 7 days. If it doesn't arrive, you can pass on this link yourself:</p>
          : <p>No email went: it isn't set up, or the mail server didn't take it (Owner &gt; Email has a test). Pass this link on to them: it lets them choose their password, once, within 7 days.</p>}
        <CopyText text={invite.invite_url} />
      </div>
      <div class="ui-modal__foot"><Button variant="primary" onClick={onClose}>Done</Button></div>
    </Modal>
  );
}

function PersonBox({ person, me, onChanged, onClose, onLink }: {
  person: Person; me: boolean; onChanged: () => void; onClose: () => void; onLink: (sent: Invite) => void;
}) {
  const [name, setName] = useState(person.name);
  const [role, setRole] = useState<string>(person.role);
  const [busy, error, run] = useAction();
  const removing = () => {
    if (!confirm(`Remove ${nameOf(person)}? They won't be able to sign in. What they've made stays.`)) return;
    void run(async () => { await api.removePerson(person.id); onChanged(); onClose(); });
  };
  return (
    <Modal title={nameOf(person)} intro={person.email} onClose={onClose}>
      <form class="ui-modal__form" onSubmit={(e) => {
        e.preventDefault();
        void run(async () => { await api.changePerson(person.id, { name, ...(me ? {} : { role: role as Person['role'] }) }); onChanged(); onClose(); });
      }}>
        <div class="ui-modal__body modal-form">
          <div class="form-grid">
            <Field label="Name" value={name} onValue={setName} autoComplete="off" />
            {!me && <Select label="Role" value={role} onValue={setRole} options={[['user', 'User: the sites they\'ve been given'], ['owner', 'Owner: everything, on every site']]} />}
          </div>
          {person.role === 'user' && <SitesOf person={person} onChanged={onChanged} />}
          {person.invited && (
            <div class="person-row">
              <span>Hasn't accepted their invitation yet.</span>
              <Button busy={busy} onClick={() => void run(async () => onLink({ name: nameOf(person), ...(await call<Omit<Invite, 'name'>>(`/people/${person.id}/invite`, 'POST')) }))}>Send it again</Button>
            </div>
          )}
          {person.twoStep && !me && (
            <div class="person-row">
              <span>Uses two-step sign-in. If they've lost their phone and recovery codes, turn it off and their password alone signs them in.</span>
              <Button busy={busy} onClick={() => void run(async () => { await call(`/people/${person.id}/clear-two-step`, 'POST'); onChanged(); })}>Turn it off</Button>
            </div>
          )}
          {me && <p class="muted small">Your password and two-step sign-in are in <Link href="/me/sign-in">My settings</Link>.</p>}
          {error && <Notice tone="error">{error}</Notice>}
        </div>
        <div class="ui-modal__foot">
          <Button variant="primary" type="submit" busy={busy}>Save</Button>
          {!me && <Button variant="danger" onClick={removing}>Remove</Button>}
        </div>
      </form>
    </Modal>
  );
}

/** Which sites someone has, and as what. Each choice is kept straight away. */
function SitesOf({ person, onChanged }: { person: Person; onChanged: () => void }) {
  const { sites } = useCurrentSite();
  const [, error, run] = useAction();
  const roleOn = (site: string) => person.sites?.find((s) => s.site === site)?.role ?? '';
  return (
    <div class="field">
      <span>Sites</span>
      <Pages items={sites ?? []} row={45} head={0}>
        {(shown) => (
          <table class="people-table"><tbody>
            {shown.map((s) => (
              <tr key={s.id}><td>{s.name}</td><td>
                <select aria-label={`${nameOf(person)}'s role on ${s.name}`} value={roleOn(s.id)} onChange={(e) => {
                  const role = e.currentTarget.value;
                  void run(async () => {
                    if (role) await api.giveSite(s.id, person.id, role as Exclude<SiteRole, 'owner'>);
                    else await api.takeSiteAway(s.id, person.id);
                    onChanged();
                  });
                }}>
                  <option value="">Not theirs</option>
                  <option value="author">Author</option>
                  <option value="editor">Editor</option>
                  <option value="manager">Manager</option>
                </select>
              </td></tr>
            ))}
          </tbody></table>
        )}
      </Pages>
      {error && <Notice tone="error">{error}</Notice>}
    </div>
  );
}

// ---------------------------------------------------------------------------- Activity

function Activity() {
  return (
    <ServerPages<{ kind: string; text: string; created_at: string }>
      of="activity" row={45} head={40} problem={describe}
      load={(limit, offset) => call(`/install/activity?limit=${limit}&offset=${offset}`)}
      empty={<p class="muted">Nothing yet. People joining, sites published and changes made here are listed as they happen.</p>}
    >
      {(rows) => (
        <table class="people-table">
          <thead><tr><th scope="col">When</th><th scope="col">What</th></tr></thead>
          <tbody>{rows.map((r, n) => <tr key={n}><td class="activity__when">{formatDate(r.created_at)}</td><td>{r.text}</td></tr>)}</tbody>
        </table>
      )}
    </ServerPages>
  );
}

// ---------------------------------------------------------------------------- Business

interface PostalAddress { line1: string; line2: string; city: string; region: string; postcode: string }
interface Business {
  name: string; accent: string; email_footer: string; address: PostalAddress; terms_url: string; privacy_url: string;
  logo: string; logo_dark: string; default_accent: string;
}

function BusinessTab() {
  const [loaded, reload] = useLoad(() => call<Business>('/install/business'), []);
  if (loaded.state === 'error') return <Notice tone="error">{loaded.error}</Notice>;
  if (loaded.state !== 'ready') return null;
  return <BusinessForm b={loaded.data} onSaved={reload} />;
}

function BusinessForm({ b, onSaved }: { b: Business; onSaved: () => void }) {
  const [value, setValue] = useState(b);
  const [saved, setSaved] = useState(false);
  const [busy, error, run] = useAction();
  const set = (change: Partial<Business>) => { setValue({ ...value, ...change }); setSaved(false); };
  const setLine = (k: keyof PostalAddress) => (v: string) => set({ address: { ...value.address, [k]: v } });
  const colour = /^#[0-9a-fA-F]{6}$/.test(value.accent) ? value.accent : b.default_accent;
  return (
    <div class="owner-row owner-row--logo">
      <Card title="Logo">
        <p class="muted small">On the sign-in page and at the top of Pages' emails. PNG, JPEG, GIF or WebP, under 1 MB; about 400 pixels wide looks sharp. Your websites have their own, in Design &gt; Brand.</p>
        <LogoSlot title="For light backgrounds" url={b.logo} kind="light" onSaved={onSaved} />
        <LogoSlot title="For dark backgrounds" url={b.logo_dark} kind="dark" onSaved={onSaved} />
      </Card>
      <form class="card form" onSubmit={(e) => {
        e.preventDefault();
        const { logo: _l, logo_dark: _d, default_accent: _a, ...body } = value;
        void run(async () => { await call('/install/business', 'PUT', body); setSaved(true); onSaved(); });
      }}>
        <div class="form-grid">
          <Field label="Business name" value={value.name} onValue={(name) => set({ name })} autoComplete="organization" />
          <div class="field">
            <span>Accent colour</span>
            <span class="colour-pair">
              <input type="color" value={colour} onInput={(e) => set({ accent: e.currentTarget.value })} aria-label="Pick the accent colour" />
              <input value={value.accent} placeholder={b.default_accent} onInput={(e) => set({ accent: e.currentTarget.value.trim() })} aria-label="Accent colour as a hex code" />
            </span>
          </div>
          <Field label="Email footer" value={value.email_footer} onValue={(email_footer) => set({ email_footer })} placeholder="A phone number, say" />
          <Field label="Address" value={value.address.line1} onValue={setLine('line1')} autoComplete="address-line1" />
          <Field label="Address, second line" value={value.address.line2} onValue={setLine('line2')} autoComplete="address-line2" />
          <Field label="Town or city" value={value.address.city} onValue={setLine('city')} autoComplete="address-level2" />
          <Field label="State or region" value={value.address.region} onValue={setLine('region')} autoComplete="address-level1" />
          <Field label="Postcode" value={value.address.postcode} onValue={setLine('postcode')} autoComplete="postal-code" />
        </div>
        <div class="form-grid">
          <Field label="Terms page" type="url" value={value.terms_url} onValue={(terms_url) => set({ terms_url })} placeholder="https://…" hint="Linked on the sign-in page. Empty: no link." />
          <Field label="Privacy policy page" type="url" value={value.privacy_url} onValue={(privacy_url) => set({ privacy_url })} placeholder="https://…" hint="Linked on the sign-in page. Empty: no link." />
        </div>
        {error && <Notice tone="error">{error}</Notice>}
        {saved && <Notice tone="success">Saved. See it in Email designs, or on the sign-in page.</Notice>}
        <div class="actions"><Button variant="primary" type="submit" busy={busy}>Save</Button></div>
      </form>
    </div>
  );
}

function LogoSlot({ title, url, kind, onSaved }: { title: string; url: string; kind: 'light' | 'dark'; onSaved: () => void }) {
  const [busy, error, run] = useAction();
  return (
    <div class="logo-slot">
      <strong class="small">{title}</strong>
      <div class={`logo-slot__box logo-slot__box--${kind}`}>{url ? <img src={url} alt="" /> : <span>No logo</span>}</div>
      <div class="actions">
        <label class="btn btn--small">
          {url ? 'Change' : 'Upload'}
          <input type="file" class="sr-only" accept="image/png,image/jpeg,image/gif,image/webp" onChange={(e) => {
            const file = e.currentTarget.files?.[0];
            e.currentTarget.value = '';
            if (file) void run(async () => { await upload(`/install/business/logo?kind=${kind}`, file); onSaved(); });
          }} />
        </label>
        {url && <button type="button" class="btn btn--small" disabled={busy}
                        onClick={() => void run(async () => { await call(`/install/business/logo?kind=${kind}`, 'DELETE'); onSaved(); })}>Remove</button>}
      </div>
      {error && <Notice tone="error">{error}</Notice>}
    </div>
  );
}

// ---------------------------------------------------------------------------- Email

interface SendingSettings {
  host: string; port: number; security: 'starttls' | 'ssl' | 'none'; username: string; sender: string;
  password_set: boolean; configured: boolean;
}

function Sending() {
  const [loaded, reload] = useLoad(() => call<SendingSettings>('/install/sending'), []);
  if (loaded.state === 'error') return <Notice tone="error">{loaded.error}</Notice>;
  if (loaded.state !== 'ready') return null;
  return (
    <div class="owner-row owner-row--wide-first">
      <SendingForm loaded={loaded} onSaved={() => { reload(); window.dispatchEvent(new Event(CHANGED)); }} />
      <SendingTest ready={loaded.data.configured} />
    </div>
  );
}

function SendingForm({ loaded, onSaved }: { loaded: Loaded<SendingSettings> & { state: 'ready' }; onSaved: () => void }) {
  const [value, setValue] = useState(loaded.data);
  const [password, setPassword] = useState('');
  const [saved, setSaved] = useState('');
  const [busy, error, run] = useAction();
  const set = (change: Partial<SendingSettings>) => { setValue({ ...value, ...change }); setSaved(''); };
  return (
    <form class="card form" onSubmit={(e) => {
      e.preventDefault();
      void run(async () => {
        const { password_set: _p, configured: _c, ...body } = value;
        const now = await call<SendingSettings>('/install/sending', 'PUT', { ...body, password });
        setValue(now); setPassword('');
        setSaved(now.configured ? `Saved. Email goes out through ${now.host}.` : 'Saved. Email is off.');
        onSaved();
      });
    }}>
      <h2 class="card__title">Mail server</h2>
      <p class="muted small">Set up once, for invitations, password resets, and messages from every website's contact forms. Any SMTP server works: your host's, or a service such as Amazon SES, Postmark or Mailgun.</p>
      <div class="form-grid">
        <Field label="Mail server" value={value.host} onValue={(host) => set({ host: host.trim() })} placeholder="smtp.example.com" hint="Empty: no email goes out." />
        <Field label="Emails come from" type="email" value={value.sender} onValue={(sender) => set({ sender })} placeholder="website@yourdomain.com" hint="An address your mail server may send from." />
        <Field label="Username" value={value.username} onValue={(username) => set({ username })} autoComplete="off" />
        <Field label="Password" type="password" value={password} onValue={setPassword} autoComplete="new-password"
               hint={loaded.data.password_set ? 'Saved. Leave empty to keep it.' : 'Kept encrypted on this server.'} />
        <Select label="Security" value={value.security} onValue={(v) => set({ security: v as SendingSettings['security'] })}
                options={[['starttls', 'STARTTLS (usually port 587)'], ['ssl', 'SSL/TLS (usually port 465)'], ['none', 'None (a server on this machine)']]} />
        <Field label="Port" type="number" value={String(value.port)} onValue={(v) => set({ port: Number(v) || 587 })} />
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      {saved && <Notice tone="success">{saved}</Notice>}
      <div class="actions"><Button variant="primary" type="submit" busy={busy}>Save</Button></div>
    </form>
  );
}

function SendingTest({ ready }: { ready: boolean }) {
  const { user } = useSession();
  const [to, setTo] = useState(user.email);
  const [sent, setSent] = useState('');
  const [busy, error, run] = useAction();
  return (
    <form class="card form" onSubmit={(e) => {
      e.preventDefault();
      setSent('');
      void run(async () => setSent((await call<{ to: string }>('/install/sending/test', 'POST', { to })).to));
    }}>
      <h2 class="card__title">Send a test</h2>
      <p class="muted small">Check the saved settings work: a short email goes to this address.</p>
      <Field label="Send it to" type="email" value={to} onValue={setTo} required />
      {error && <Notice tone="error">{error}</Notice>}
      {sent && <Notice tone="success">Sent to {sent}. Nothing after a few minutes? Look in the junk folder.</Notice>}
      <div class="actions"><Button type="submit" busy={busy} disabled={!ready}>Send a test</Button></div>
    </form>
  );
}
