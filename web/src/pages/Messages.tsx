/**
 * Messages (0.19): what visitors send with Contact form sections. Each is kept here; when Settings →
 * Email is set up, it's emailed to you too, with Reply to set to the visitor.
 */

import { Pages } from '@studioapps/ui';
import { useEffect, useState } from 'preact/hooks';
import { api, type Message } from '../api';
import { navigate } from '../router';
import { useCurrentSite } from '../site';
import { describe, Notice } from '../ui';

function when(iso: string): string {
  return new Date(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
}

export function Messages() {
  const { siteId, error: siteError } = useCurrentSite();
  const [list, setList] = useState<Message[] | null>(null);
  const [mail, setMail] = useState(true);
  const [open, setOpen] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!siteId) return;
    api.messages(siteId).then((r) => { setList(r.messages); setMail(r.mail); }, (e) => setError(describe(e)));
  }, [siteId]);
  if (siteError) return <div class="screen"><Notice tone="error">{siteError}</Notice></div>;
  const shown = list?.find((m) => m.id === open) ?? null;

  const choose = async (m: Message) => {
    setOpen(m.id);
    if (!m.read && siteId) {
      try {
        await api.markMessage(siteId, m.id, true);
        setList((all) => all && all.map((x) => (x.id === m.id ? { ...x, read: true } : x)));
        window.dispatchEvent(new Event('ps-messages'));
      } catch { /* shown as unread until it works */ }
    }
  };
  const remove = async (m: Message) => {
    if (!siteId || !confirm(`Delete the message from ${m.fields.name || m.fields.email}?`)) return;
    try {
      await api.deleteMessage(siteId, m.id);
      setList((all) => all && all.filter((x) => x.id !== m.id));
      setOpen(null);
      window.dispatchEvent(new Event('ps-messages'));
    } catch (e) { setError(describe(e)); }
  };
  const unread = async (m: Message) => {
    if (!siteId) return;
    await api.markMessage(siteId, m.id, false);
    setList((all) => all && all.map((x) => (x.id === m.id ? { ...x, read: false } : x)));
    setOpen(null);
    window.dispatchEvent(new Event('ps-messages'));
  };

  return (
    <div class="screen">
      <header class="page-header">
        <div>
          <h1>Messages</h1>
          <p class="muted">What visitors send with the Contact form sections on your pages.</p>
        </div>
      </header>
      {error && <Notice tone="error">{error}</Notice>}
      {!mail && (
        <Notice tone="info">
          Messages arrive here. To have them emailed to you as well, set up <button type="button" class="link-btn"
            onClick={() => navigate('/settings/email')}>Settings → Site email</button>.
        </Notice>
      )}
      {list && list.length === 0 && (
        <div class="empty">
          <h2>No messages yet</h2>
          <p>Add a Contact form section to a page, and what visitors send shows here.</p>
        </div>
      )}
      {list && list.length > 0 && (
        <div class="messages">
          <div class="messages__list-box">
          <Pages items={list} row={78} head={0}>
            {(page) => (
          <ul class="messages__list" role="list">
            {page.map((m) => (
              <li key={m.id}>
                <button type="button" class={`message-row${m.id === open ? ' is-active' : ''}${m.read ? '' : ' is-unread'}`}
                        aria-current={m.id === open ? 'true' : undefined} onClick={() => void choose(m)}>
                  <span class="message-row__who">{m.fields.name || m.fields.email}{!m.read && <span class="badge badge--changed">New</span>}</span>
                  <span class="message-row__what">{m.fields.subject || m.fields.message}</span>
                  <span class="muted small">{when(m.at)} · {m.page}</span>
                </button>
              </li>
            ))}
          </ul>
            )}
          </Pages>
          </div>
          <section class="message" aria-label="Message">
            {!shown ? <p class="muted">Choose a message to read it.</p> : (
              <>
                <header class="message__head">
                  <div>
                    <h2>{shown.fields.subject || `From ${shown.fields.name || shown.fields.email}`}</h2>
                    <p class="muted small">
                      {shown.fields.name && <>{shown.fields.name} · </>}<a href={`mailto:${shown.fields.email}`}>{shown.fields.email}</a>
                      {shown.fields.phone && <> · <a href={`tel:${shown.fields.phone.replace(/\s+/g, '')}`}>{shown.fields.phone}</a></>}
                      {' · '}{when(shown.at)} · from {shown.page}
                    </p>
                  </div>
                  <div class="actions">
                    <a class="btn btn--primary" href={`mailto:${shown.fields.email}?subject=${encodeURIComponent(`Re: ${shown.fields.subject || 'your message'}`)}`}>Reply</a>
                    <button type="button" class="btn" onClick={() => void unread(shown)}>Mark unread</button>
                    <button type="button" class="btn btn--danger" onClick={() => void remove(shown)}>Delete</button>
                  </div>
                </header>
                <p class="message__body">{shown.fields.message}</p>
                {shown.emailed && shown.emailed !== 'sent' && <Notice tone="error">It wasn't emailed: {shown.emailed}</Notice>}
                {shown.emailed === 'sent' && <p class="muted small">Emailed to you as well.</p>}
              </>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
