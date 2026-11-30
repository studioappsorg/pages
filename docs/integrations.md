# Integrations

PublishStudio uses two other Studio apps: **FormStudio** for forms and **MailStudio** for newsletter signups. PublishStudio has no form handling of its own, so everything a visitor sends goes straight to the app that handles it.

## Connecting an app

Owners connect each app per site in **Settings → Studio Apps**, giving:

- **Address:** where the app is served, such as `https://forms.example.com` or `https://studio.example.com/forms`. It must use `https://`, except for `localhost` while developing.
- **API key:** made in that app for this site. Read access is enough.

**Save and check** calls the app's `GET /api/v1/me` with `Authorization: Bearer <key>` and shows the result. It expects:

```json
{"id": "key_…", "name": "Website", "scopes": ["read"], "account_id": "acc_…"}
```

`account_id` comes from MailStudio and is used in signup addresses. FormStudio leaves it out.

The key stays on the server. The settings screen only learns whether a key is saved, never the key itself. It isn't exported with templates and isn't written into published pages, which carry public addresses only.

A section appears in the editor's palette once its app is connected. If an app is disconnected, its sections stay on their pages, but the published site shows nothing for them and the editor's preview says what's missing.

## FormStudio: the Form section

**Picking a form** uses `GET /api/v1/forms?status=open&limit=100` and expects `{"data": [{"id", "name", "slug", "status"}, …]}`. Only forms that are open and have a simple slug (letters, digits, `-` and `_`) are offered. The section stores the form's `id`, `slug` and `title`.

**On the page** the section renders:

```html
<iframe class="form__frame" src="https://forms.example.com/f/contact?embed=1" title="Contact"
        data-ps-frame="https://forms.example.com" style="height: 640px"></iframe>
<p class="form__alt"><a href="https://forms.example.com/f/contact">Open the form on its own page</a></p>
```

There is also a short script, added only to pages with a form. It listens for FormStudio's messages from that frame and FormStudio's origin only:

- `{"height": <px>}` sets the frame's height, so the form never has an inner scrollbar.
- `{"formstudio": "loaded"}` after the first load, for example after sending, scrolls the top of the form back into view if it's above the screen. The scroll is instant for visitors who prefer reduced motion.

FormStudio's embedded page must allow being framed by the site (`frame-ancestors`) and post those messages to its parent, which FormStudio 1.0 does.

The editor's preview allows frames from the connected FormStudio's origin only (`frame-src`), and still no scripts.

### Planned: forms drawn in the site's theme

To render a form natively, FormStudio needs three additions:

| Need | Endpoint |
|---|---|
| The form's definition | `GET /api/v1/forms/{id}/schema` → fields (key, type, label, required, options, help), submit label, consent text, honeypot field name |
| A timing token fetched when the page loads (a token baked into a static page would expire) | `GET /f/{slug}/token`, with CORS for the site's origin |
| Sending in place with field errors | CORS on `POST /f/{slug}` with `Accept: application/json`, and `_redirect` for a no-JS thank-you page on the site |

Once these exist, simple forms (no steps, conditions, uploads or captcha challenge) can be drawn natively, and every other form keeps using the frame.

## MailStudio: the Newsletter signup section

**Picking a list** uses `GET /api/v1/lists?limit=200` and expects `{"data": [{"id", "name", "double_opt_in", "signup": {"enabled"}}, …]}`. Lists whose signup form is switched off are marked, because MailStudio turns those signups away.

**On the page** the section is an ordinary HTML form in the site's own theme. It needs no JavaScript:

```html
<form method="post" action="https://mail.example.com/a/acc_7/f/lst_1">
  <input name="first_name"> <input name="last_name">     <!-- when "Ask for their name" is on -->
  <input type="email" name="email" required>
  <input name="website" tabindex="-1">                    <!-- MailStudio's honeypot, hidden off-screen -->
  <button type="submit">Subscribe</button>
</form>
```

If the key's account is unknown (an older single-account MailStudio), the address is `<MailStudio>/f/<list>`.

MailStudio handles the rest:

- double opt-in and the confirmation email
- rate limits and suppressed addresses
- the consent record

Afterwards visitors see MailStudio's thank-you page, or the page set as the list's *redirect URL* in MailStudio.
