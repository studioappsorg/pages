# Redirects and contact forms (0.19)

## Redirects

When a page or post that has been published changes its address, its old address keeps working: it
redirects to the new one. If a blog's address changes (`/notes` to `/journal`), every published
post's old address redirects too.

- **Short chains:** if A redirects to B and B then moves to C, A goes straight to C.
- **Moving back:** when a page moves back to an old address, that address's redirect goes.
- **Pages win:** if a page uses an old address again, the page shows, and Settings marks the redirect
  "a page uses this now".

**Settings → Redirects** lists them all and adds your own: any old address (an old site's
`/dials.php`, say) to a page here (`/features`) or to another site (`https://…`).

Redirects go live when you publish, in three forms so they work on any host:

| File | For |
|---|---|
| `_ps/redirects.json` | PublishStudio's own hosting and StudioHub answer with a permanent (301) redirect |
| `_redirects` | Netlify and Cloudflare Pages |
| a small page at each old address | any other host: it forwards at once and gives search engines the new address |

The editor's preview follows redirects too.

## Contact form

Add a **Contact form** section (Actions) to any page. It asks for an email address and a message,
plus a name, a phone number and a subject if you choose. Its heading, intro, button, thank-you text
and a note under the form can all be changed.

- **Messages** (in the main menu) keeps everything visitors send, newest first, with a count of new
  ones. **Reply** opens your email app; messages can be marked unread or deleted.
- **Settings → Email** sends each message to you as well, with Reply going straight to the visitor.
  Any SMTP server works: your host's, or a service such as Amazon SES, Postmark or Mailgun. The password
  is stored encrypted. **Send a test email** checks it. Without a mail server, messages still arrive in
  Messages.
- **No JavaScript needed:** the form posts to the site, and the visitor comes back to the page, where
  the section shows its thanks (or asks them to check and try again).
- **Spam is kept out without puzzles:** a hidden field people never fill in (robots are thanked, and
  nothing is kept), no more than five messages in ten minutes from one visitor, and length limits.

Like connections, the form needs the site to be served by PublishStudio (its own hosting or
StudioHub). A site exported as plain files to another host shows the form, but it can't send.
FormStudio remains the choice for longer forms, with their own fields and workflows.
