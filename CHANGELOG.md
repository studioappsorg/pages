# Changelog

## 0.8.0 — 30 November 2026

On a server: the installer, the Docker image, sites on their own domains, backups and StudioHub.

- **Installer** (`curl -fsSL https://getstudioapps.com/publish | sudo bash`): installs Docker if needed and
  sets up the server's shared Caddy (studio-edge's `studioapps` command, pinned by version and SHA-256).
  PublishStudio runs behind it in `/opt/studioapps/publishstudio`, alongside any other Studio apps.
  Checks the address points at the server, supports `--dry-run` and `--yes`, and is safe to run again.
- **Sites on their own domains:** *Settings → Site → Domain*, with the `www` (or bare) name sent to it,
  a DNS check that says what to change (and recognises Cloudflare's proxy), and the state: *Being set
  up*, *Live*, or Caddy's message. A hook on the server hands the domains to the shared Caddy, which
  checks them before reloading. The app serves each site's published files itself: only those files,
  `/dl/<item>/` (counted) and `/_ps/health` are reachable at a site's domain.
- **The `publishstudio` command** on the server: `status`, `logs`, `update` (backs up first), `backup`,
  `restore`, `sites`, `publish`, `reset-password`, `template-install`, `apply-domains`; a daily backup
  keeps two weeks.
- **Backup and restore:** one `.tar.gz` of everything, databases copied with SQLite's online backup.
  Restoring checks every name in the archive, backs up the current data first, and leaves the app running
  as before if anything goes wrong.
- **Docker image** `ghcr.io/studioappsorg/publishstudio`, built for Intel/AMD and ARM on each release tag,
  with the installer and its SHA-256 attached to the GitHub release.
- **StudioHub:** the same contract as MailStudio. PublishStudio runs at `/publish`, the hub signs people in
  and gives their role, each hub account has its own data folder (starting with the sample site), and the
  hub's signed calls provision accounts, keep people in step and move local logins over.
- CI now also lints and dry-runs the installer, builds and starts the image, and checks addresses against
  studio-checks. New `docs/install.md`; design doc §14 updated, and the fuller FormStudio integration
  noted for after 1.0.
- 167 tests, plus a full run on Docker: the real installer and studio-edge with Caddy 2.10, installing,
  running again, a site on its own domain with `www` redirected, publish, backup, restore and update.

## 0.7.0 — 30 November 2026

Forms and newsletter signups, from FormStudio and MailStudio.

- **Settings → Studio Apps** (owners): connect FormStudio and MailStudio with their address and an API key
  (read access is enough). **Save and check** asks the app who the key belongs to and shows the answer.
  Keys stay on the server: never shown again, never exported with a template, never in published pages.
- **Form section:** pick a published FormStudio form from a list. It's shown in FormStudio's own frame,
  which grows to fit the form (no inner scrollbar) and brings the form back into view after sending, with
  a link to the form's own page underneath. Changes made in FormStudio show at once, without republishing.
  Works with FormStudio 1.0 as it is.
- **Newsletter signup section:** pick a MailStudio list. The form is plain HTML in the site's own theme
  (email, optionally first and last name, MailStudio's hidden spam field), posting straight to the list's
  signup address; MailStudio does the confirmation email, limits and consent records. Lists whose signup
  form is switched off are marked in the picker. Band or plain style.
- Sections for an app appear in the palette once it's connected. Disconnected, they publish nothing, and
  the editor's preview says what's missing. The preview allows frames from the connected FormStudio only,
  and still no scripts.
- Buttons in sections now use the site's font.
- Design doc: open question 4 decided (FormStudio's frame now; forms drawn in the site's theme once
  FormStudio adds a schema endpoint, a token endpoint and CORS). New `docs/integrations.md`.
- The quality check now includes a signup form. 132 tests, plus a browser run-through against stand-ins for
  both apps: connect, add both sections, publish, the frame fitting the form, and a signup arriving.

## 0.6.0 — 30 November 2026

Static publishing.

- **Publish button** in the app bar (owners): builds the whole site as plain files and reports what
  changed, with a link to the published site. The last 20 publishes are kept in the site's history.
- **Plain files with relative addresses**, so the output works from any folder or host. Only files whose
  content changed are written; files no longer part of the site are removed (tracked in
  `.publishstudio-manifest.json`). Drafts, scheduled items and item templates are left out, and drafts
  drop out of the menu.
- **Generated alongside the pages:** a 404 page, `robots.txt`, collection feeds, and — once the site
  address is set — `sitemap.xml` and absolute feed links. Downloads get small `dl/<item>/` pages that
  forward to the file.
- **Sharing tags:** canonical address, Open Graph and Twitter cards, using the page's image or the
  site's share image.
- **Settings → Site → Publishing:** site address, share image, and visitor statistics (GoatCounter,
  Plausible or Umami), added to published pages only, never to the editor's preview.
- **Favicon:** a default one from the site's first letter on its accent colour.
- **Quality check** (`quality/check_site.py`, run in CI): builds and publishes the sample site with a
  post and a guide, then runs Lighthouse on mobile and desktop (95 or more in every category on every
  page) and axe in light and dark at desktop and phone widths.
- Fixes found by the check: heading levels in Cards grid, Collection list and Download list; the About
  page now has a page header; template images carry their width and height. Product site 0.2.1.
- 120 tests, plus a browser run-through of settings, publishing and the published site.

## 0.5.0 — 30 November 2026

Collections and the blog.

- **Collections screen:** collections down the left, their items in the middle, the item's fields beside
  a live preview of its page. Fields save themselves a moment after you stop typing; publishing, the date
  and the address save at once. Drafts' addresses follow their title until first published.
- **New collection** from a preset, each with an index page at its address and an item page laid out with
  the site's menu and footer:
  - **Blog:** cover image or video, category, tags, article; grid list; RSS feed.
  - **Guides:** PDF downloads grouped by category, with file size, page count and download counts.
  - **Releases:** a timeline, newest first, with a feed.
  - **Something else:** title and text, then your own fields.
- **Collection settings** (owners): name, address, order, feed, and the fields (text, formatted text,
  image, video, file, link, tags, number, date, yes/no).
- **Drafts and scheduling:** published items with a future date stay hidden until then.
- **New sections:** Collection list (list, grid or timeline; filter by category or tag; limit), Article
  (an item's page: meta, cover or video, text, download button, tags, back link) and Download list. The
  hero takes a video too. Videos play muted on a loop, and show their poster image instead when the
  visitor has asked for reduced motion.
- **Item pages** at `<collection address>/<item address>`, with the item's title and summary as the page
  title and description. The item page itself isn't reachable as a page.
- **RSS** at `<collection address>/feed.xml`, linked from every page.
- **Downloads** go through `/dl/<item>`, which counts them and then sends the file.
- **Media library** takes PDFs (page counts read with pypdf) and MP4 or WebM videos up to 100 MB, checked
  by their content, not their name. Files are served with a sandboxing Content-Security-Policy.
- New field editors: file and video (from the media library), tags, and collection.
- 112 tests, plus a browser run-through of collections, posts and a guide with a PDF.

## 0.4.0 — 30 November 2026

Templates.

- **Templates screen**, laid out like WordPress's Themes: installed templates as cards (the active one
  first), search, details, live preview, activate, and an Add template card.
- **Install from a zip** (owners). Before anything is installed, the zip is checked: paths that leave its
  folder, links, unknown file types, too many or too large files and zip bombs are refused; every image
  and font must really be one; `template.json` is checked field by field. Component HTML is rebuilt with
  only allowed elements and attributes (no scripts, event handlers, inline styles, frames or forms; no
  unsafe addresses), and CSS is left out if its braces don't balance, it uses escapes outside strings,
  `@import`, `expression()` or `url()` pointing anywhere but the template's own assets. You get a report
  of what was taken out.
- **Every time a template's section is rendered**, its finished HTML is cleaned again with nh3.
- **Live preview** shows your own site in another template's design (any page, light or dark) before
  anything changes.
- **Activate** changes the design only. Pages, sections, images and settings stay. Sections whose
  component the new template doesn't have keep working in the new colours and fonts, or can be switched
  to one of its components as part of activating.
- **Start a new site** from any template, and **add pages** from a template to the current site (as drafts).
- **Export as template:** name, id, version, licence, which pages, with content or structure only.
  Images from the media library travel with it; menu links to pages left out are dropped. The zip
  installs again as a template.
- **Bundled web fonts:** templates can include WOFF2/WOFF fonts in `assets/fonts/`, loaded with
  `@font-face` for every visitor. The theme editor marks them "(included)".
- **Starters:** *Product site* now uses Gelasio and DM Sans (SIL Open Font License, included), and a second
  starter, **Quiet**, brings two sections of its own (Quiet banner and Note). Starters install or update
  themselves on start-up.
- The palette shows each site's own components as well as the core library.
- 103 tests, including unsafe zips and components, plus a browser run-through of the Templates screen.

## 0.3.0 — 30 November 2026

Media, themes and site-wide settings.

- **Media library** (new Media screen): upload by button or drag and drop. Every image is checked to be
  a real JPEG, PNG, WebP, GIF or AVIF, turned the right way up, stripped of camera and location details,
  saved as WebP at no more than 2400 px wide, with smaller copies at 480, 960 and 1600 px. Animated GIFs
  are kept as they are. Name and describe each image, see which pages use it, and delete it (with a warning
  naming those pages).
- **Image fields** open the media library in a dialog (upload from there too), keep the template's own
  images in a list, and still take an https address.
- **Responsive images:** library images get `srcset`, `sizes`, `width` and `height` automatically, and the
  library's description is used whenever a section leaves its own blank.
- **Theme editor** (Settings → Theme, owners): colours for light and dark mode, heading and text fonts,
  corners, page width and spacing, with a live preview of the home page that switches between modes.
  Saved themes are checked token by token.
- **Site settings:** the site's name and description, and the navigation menu (pages or addresses, in
  order, any of them shown as a button).
- **Site values:** owners add their own values (text, formatted text, link, image address, number, yes/no).
  Write `{{globals.key}}` in any text on any page and it shows the value; change it once in Settings and
  every page follows. Only these tokens are filled in, as plain text; nothing else in a field is treated
  as a template.
- **Saved sections:** "Save to palette" keeps a section as it is; it appears under Saved in the palette.
- API: theme, site values and their schema, media (upload, list, update, usage, delete), presets, and a
  theme to try out in the preview.
- 89 tests, plus a browser run-through of media, saved sections and every Settings tab.

## 0.2.0 — 30 November 2026

Editing.

- **Sign-in:** the first visit creates the owner's login; after that, Log in. Passwords hashed with
  scrypt; sessions in an HttpOnly cookie, with only a hash of the token stored; a CSRF token on every
  change; failed logins throttled (10 per 15 minutes per email and per address). Everything except
  `/health` now needs signing in, including the development site.
- **Section editor:** pages and sections down the left, the live preview in the middle, the selected
  section's fields on the right (both side panels resizable and remembered).
  - Add sections from the palette (below the selected one, or above the footer), or drag them into place.
  - Reorder by dragging or with the arrow buttons; duplicate and delete.
  - Click any section in the preview to select it.
  - Fields for every type: text, multi-line text, markdown, rich text, image (pick from the site's
    images or give an address), link (with the site's pages offered), select, toggle, number, date,
    colour, and lists (add, reorder, remove, collapse).
  - Typing updates the preview within a moment, and saves shortly after you stop. "All changes saved"
    shows when it's done, and leaving the page finishes any save first.
  - The preview is rendered by the server with the publishing renderer, in a sandboxed frame with scripts
    off, keeping its scroll position between updates.
- **Pages:** create, rename, change address, describe for search engines, mark draft or published,
  duplicate and delete (not the home page). A new page starts with the home page's navigation and
  footer and a page header with its title.
- **Eight new components:** page header, image, quote, questions and answers, columns, feature list,
  divider or space, buttons (15 in all).
- New sections store their component's defaults, so what's saved is what you see.
- API: setup, login, logout, me; create, update, delete, duplicate and order pages; add, update,
  delete, copy and order sections; draft preview; the site's assets.
- 78 tests, plus a browser run-through of the editor.

## 0.1.0 — 30 November 2026

The foundations.

- **Renderer:** the placeholder language (`{{field}}`, `{{#if}}`, `{{#unless}}`, `{{#each}}` with
  `@index`/`@number`/`@first`/`@last`, comments). Everything is escaped; there is no raw HTML and no
  code, so shared templates can't run anything. Errors say which line.
- **Field types:** text, rich text and markdown (sanitised with nh3), image, gallery, link (unsafe
  schemes such as `javascript:` dropped), select, toggle, number, date, colour (theme colours only),
  and lists of sub-fields.
- **Themes:** tokens → CSS variables for light and dark, each value checked so nothing else can reach
  the stylesheet. Text on the accent colour picks white or dark automatically for contrast.
- **Base styles:** fluid type and spacing, buttons, prose, skip link, reduced-motion support.
- **Core components:** navigation bar, hero (image right / centred), text, image and text, cards,
  call to action, footer. Each component's CSS is nested in its own class.
- **Storage:** main database (sites) and one database per site, with migrations and a backup before
  any migration of an existing database.
- **Product site** starter template and the **Lumen** sample site, created on first run.
- **API:** health, sites, pages, page detail, components, preview.
- **Dev site server** at `/site/<site id>/`, with a strict Content-Security-Policy (no scripts).
- **Web app:** Studio top toolbar, light/dark, Pages screen with a resizable page list and live
  preview at desktop, tablet and phone widths (all remembered).
- **VS Code:** one press of play (setup, web watch, server in the Debug Console, browser opens).
- 66 tests; ruff, mypy (strict) and tsc clean.
