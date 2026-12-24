# Search, people and hooks (0.20)

0.20 also renames the app. PublishStudio is now **Pages** (StudioApps Pages), in line with Campaign and Ledger. See [The new name](#the-new-name) at the end.

## Site search

Add a **Search** section to any page, usually a page of its own at `/search` linked from the menu. Visitors type and see results as they go: titles, a passage around the words they typed with those words marked, and how many there are.

- **What's searched:** every published page and post, as visitors see it. Only the page's main content counts, not menus, footers, forms or scripts. A page kept out of search engines (`noindex` in its SEO settings) is left out of search too.
- **How:** publishing writes `_ps/search.json`, the words of every page and post. The section's script loads it the first time someone searches and looks through it in the browser. Search therefore works on any host and needs no server. The index is written only when a page has a Search section.
- **Results:** every word must be found. Pages with a word in the title come first, then a word in the description, then the most mentions. Accents don't matter (*Zoë* finds *zoe*).
- **The address keeps the search** (`/search?q=dial`), so a search can be shared, bookmarked and returned to. A link to `/search?q=…` opens with the results showing.
- **Without JavaScript,** the form searches DuckDuckGo for the site's own address, once the address is set in Settings → Site.
- **Settings in the section:** heading, intro, the label on the box, the button, how many results to show (10 by default), and what to say when nothing matches.

The editor's preview searches drafts too, so a page can be checked before it's published.

## People and roles

Owners can do everything, on every site. Everyone else sees only the sites they've been given, each with a role:

| Role | Can |
|---|---|
| **Manager** | Everything on that site: its settings, brand, connections, email, domain, hooks, collections' setup, the section builder, activating a template, and who else works on it. |
| **Editor** | Pages, posts, media, menus, site values, redirects and messages, and publishing. |
| **Author** | Writes posts and uploads images. Changes their own posts only, and doesn't publish them: an editor or manager does. Can't read visitors' messages or the site's settings. |

Only owners look after the install itself: its people, templates (uploading, deleting, starting a new site) and section packs (installing, removing).

**Settings → Site people** shows who works on the site. Managers give the site to someone, change their role or take it away. Owners also see **Everyone who can sign in**, where they add people with a password they hand over, make someone an owner, or remove them. There's always at least one owner.

Behind **StudioHub**, people and their passwords come from the hub, and a hub owner is an owner here. Who works on which site, and as what, is still set here.

Authors see only **Collections** and **Media**. In a post they wrote, the *Published* box is replaced by a note to let an editor know when it's ready. They can open other people's posts to read them, but not change them.

Before 0.20, every user could edit every site. Updating keeps that: each existing user becomes an editor on every existing site. Posts written before 0.20 have no author recorded, so only editors and managers change them.

The rules live in one place on the server, `access.py`, and apply to every request. A test checks that every rule names a real route, so a typo can't quietly let a change through.

## Hooks

**Settings → Hooks** (managers) lists the addresses Pages tells when something happens on the site:

| Event | When | The message carries |
|---|---|---|
| `published` | The site is published | The site's address, how many pages and posts went out, and `archive`: a link to a zip of the published files, good for an hour, with no sign-in needed |
| `message` | A visitor sends a Contact form | The message: page, name, email, what they wrote |
| `saved` | A page or post changes | Which one, and who changed it. At most every ten minutes for each, like its history |

Each is a `POST` of JSON with these headers:

```
Content-Type: application/json
X-Pages-Event: published
X-Pages-Delivery: dlv_…
X-Pages-Signature: sha256=<hex HMAC-SHA256 of the body, keyed with the hook's secret>
```

From 0.27 the body is the Studio Apps event (contract 2), the same one StudioHub receives: `id`,
`type` (`site.published`, `message.received` or `page.saved`), `account` (the StudioHub account
behind the hub, `null` on its own), `occurred_at`, `actor` (the visitor, for a message), `data`
and `link`. The keys from before 0.27 (`event`, `site`, `at` and the event's own) stay alongside
until 0.29:

```json
{"id": "evt_…", "type": "site.published", "account": null, "occurred_at": "2026-12-01T12:00:00Z",
 "actor": null, "data": {"site": {"id": "site_…", "name": "Lumen"}, "address": "https://lumen.example", …},
 "link": null,
 "event": "published", "site": {"id": "site_…", "name": "Lumen"}, "at": "2026-12-01T12:00:00Z",
 "address": "https://lumen.example", "pages": 12, "items": 3,
 "archive": "https://pages.example.com/_ps/archive/….zip", "archiveExpires": 3600}
```

A message's `data` has `message_id`, `name`, `email`, `phone`, `subject`, `message`, `fields`,
`page` and `site`, and its `id` (`message-msg_…`) is the same one StudioHub gets, so StudioHub's
automations can start from `message.received`. Pages offers automations no actions: a sale made
on a site is invoiced by Ledger, so automations start from Ledger's `invoice.paid`.

To check a message, work out the HMAC of the raw body with the secret and compare it with the header in constant time. In Python:

```python
import hashlib, hmac
expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
ok = hmac.compare_digest(expected, request.headers["X-Pages-Signature"])
```

- **Secrets:** leave the secret empty and one is made, shown once when saved. It's stored encrypted, like connection keys.
- **Addresses** must use `https://`, except on this computer (`http://localhost`). They're checked as connections' are: never link-local or cloud metadata addresses, and behind StudioHub never the server's private ones.
- **Delivery:** messages go out in the background, one try each, with a ten-second limit. *Last:* shows how the last one went. **Send a test** sends a `ping` and says what came back.
- **Copying the site elsewhere** is what the `published` hook's `archive` link is for. A small script (or a pack's service) downloads the zip and puts it on another host, a CDN or a backup.

Behind StudioHub, the archive link works only for programs that can sign in through the hub's gateway.

## What packs can add besides sections

Packs stay declarative: they bring files, never code that runs in Pages. 0.20 adds two things to `pack.json`.

**Field types:** ready-made fields the pack's section types can use by name.

```json
"fieldTypes": [
  {"id": "astro/sign", "base": "select", "options": ["Aries", "Taurus", "Gemini"], "help": "Sun sign"}
]
```

A field `{"key": "sign", "type": "astro/sign", "label": "Sign"}` in the pack's `type.json` then becomes a select with those options. The field's own settings win over the field type's. The base is one of text, markdown, number, toggle, select, link, image, date or color. A field type sets only field settings (options, default, help, multiline, min, max, step, placeholder, label), so it can never be more than a field.

**Hooks ready to fill in:** for a service the pack goes with.

```json
"hooks": [
  {"id": "copy", "name": "Copy to my host", "event": "published", "url": "https://deploy.example/pages",
   "description": "Sends the published files to your host."}
]
```

They appear in Settings → Hooks as **Add: Copy to my host** on every site that has the pack on. Choosing one fills in a new hook, which the manager checks and saves. A pack can be only hooks, with no sections.

## The new name

| | Before | Now |
|---|---|---|
| Python package | `publishstudio` | `studioapps.pages` (a namespace package: never add `server/studioapps/__init__.py`) |
| Distribution and command | `publishstudio` | `studioapps-pages`, `pages` |
| Settings | `PUBLISHSTUDIO_*` | `PAGES_*` |
| Image | `publishstudio` | `ghcr.io/studioappsorg/pages` |
| Install address | `/publish` on getstudioapps.com | `getstudioapps.com/pages` |
| Server folder, data file | `/opt/studioapps/publishstudio`, `publishstudio.db` | `/opt/studioapps/pages`, `pages.db` |
| Behind StudioHub | `/publish` | `/pages` |
| Other apps | MailStudio, FormStudio | Campaign, Forms (saved connections move over by themselves) |

The repository is `studioappsorg/pages`. Nothing was released under the old names, so nothing reads them. studio-checks' `addresses.json` changes to match, with the patch beside this release.

Section packs and templates now say `requiresPages` where they said `requiresPublishStudio`.
