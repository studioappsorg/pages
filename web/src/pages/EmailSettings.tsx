/**
 * Settings → Email (0.19): the mail server that sends you the messages from Contact form sections.
 * Without one, messages still arrive in Messages.
 */

import { useEffect, useState } from 'preact/hooks';
import { api, type MailSettings } from '../api';
import { describe, Notice } from '../ui';

const EMPTY: MailSettings = { host: '', port: 587, security: 'starttls', username: '', hasPassword: false, from: '', to: '', configured: false };

export function EmailTab({ siteId }: { siteId: string }) {
  const [value, setValue] = useState<MailSettings>(EMPTY);
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.mail(siteId).then(setValue, (e) => setError(describe(e))); }, [siteId]);
  const set = (changes: Partial<MailSettings>) => setValue({ ...value, ...changes });

  const save = async (e: Event) => {
    e.preventDefault();
    setError(null); setMessage(null); setBusy(true);
    try {
      const saved = await api.saveMail(siteId, { ...value, password });
      setValue(saved); setPassword('');
      setMessage(saved.configured ? 'Saved. Messages will be emailed to ' + saved.to + '.' : 'Saved. Messages arrive in Messages only.');
    } catch (err) { setError(describe(err)); } finally { setBusy(false); }
  };
  const test = async () => {
    setError(null); setMessage(null); setBusy(true);
    try {
      const r = await api.testMail(siteId);
      if (r.sent) setMessage(`A test email is on its way to ${r.to}.`); else setError(r.error ?? "It couldn't be sent.");
    } catch (err) { setError(describe(err)); } finally { setBusy(false); }
  };

  return (
    <div class="card email-settings">
      <h2>Email</h2>
      <p class="muted small">Messages from Contact form sections always arrive in Messages. Set up a mail server to have each one
        emailed to you as well, with Reply going straight to the visitor. Any SMTP server works: your host's, or a service such as
        Amazon SES, Postmark or Mailgun.</p>
      {error && <Notice tone="error">{error}</Notice>}
      {message && <Notice tone="success">{message}</Notice>}
      {value.throughHub ? (
        <form class="form-grid" onSubmit={(e) => void save(e)}>
          <Notice tone="info">Emails go through StudioHub, with your business's sending setup there (Business → Sending). Just say where messages go.</Notice>
          <label class="field"><span>Send messages to</span>
            <input type="email" value={value.to} placeholder="you@yourdomain.com" onInput={(e) => set({ to: e.currentTarget.value })} />
            <small class="hint">Leave empty to keep messages in Messages only.</small>
          </label>
          <div class="actions">
            <button type="submit" class="btn btn--primary" disabled={busy}>Save</button>
            {value.configured && <button type="button" class="btn" disabled={busy} onClick={() => void test()}>Send a test email</button>}
          </div>
        </form>
      ) : (
      <form class="form-grid" onSubmit={(e) => void save(e)}>
        <label class="field"><span>Mail server</span>
          <input value={value.host} placeholder="smtp.example.com" spellcheck={false} onInput={(e) => set({ host: e.currentTarget.value })} />
          <small class="hint">Leave empty to keep messages in Messages only.</small>
        </label>
        <label class="field"><span>Port</span>
          <input type="number" min={1} max={65535} value={value.port} onInput={(e) => set({ port: Number(e.currentTarget.value) })} />
        </label>
        <label class="field"><span>Security</span>
          <select value={value.security} onChange={(e) => set({ security: e.currentTarget.value as MailSettings['security'] })}>
            <option value="starttls">STARTTLS (usually port 587)</option>
            <option value="ssl">SSL/TLS (usually port 465)</option>
            <option value="none">None (a server on this machine)</option>
          </select>
        </label>
        <label class="field"><span>Username</span>
          <input value={value.username} autocomplete="off" onInput={(e) => set({ username: e.currentTarget.value })} />
        </label>
        <label class="field"><span>Password</span>
          <input type="password" value={password} autocomplete="new-password"
                 placeholder={value.hasPassword ? 'Kept (type a new one to change it)' : ''} onInput={(e) => setPassword(e.currentTarget.value)} />
          <small class="hint">Kept encrypted on this server.</small>
        </label>
        <label class="field"><span>From</span>
          <input type="email" value={value.from} placeholder="website@yourdomain.com" onInput={(e) => set({ from: e.currentTarget.value })} />
          <small class="hint">An address your mail server may send from.</small>
        </label>
        <label class="field"><span>Send messages to</span>
          <input type="email" value={value.to} placeholder="you@yourdomain.com" onInput={(e) => set({ to: e.currentTarget.value })} />
        </label>
        <div class="actions">
          <button type="submit" class="btn btn--primary" disabled={busy}>Save</button>
          {value.configured && <button type="button" class="btn" disabled={busy} onClick={() => void test()}>Send a test email</button>}
        </div>
      </form>
      )}
    </div>
  );
}
