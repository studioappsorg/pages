# Pages — Design Doc (draft v0.11)

*StudioApps.org Pages · install path `/pages`*

A simple, elegant website builder for small businesses. Sites are built from **components** (sections) arranged on **pages**, styled by a **theme**, and packaged as **templates** in JSON so they can be installed from a library or a share link, edited, and exported again.

Same philosophy as the other Studio apps: everything a small business needs and nothing it doesn't. SQLite storage, one press of play to run, and the same top-toolbar UI and linen/navy light and dark colours.

---

## 1. Goals and non-goals

**Goals**
- Build a usable site in minutes from an installed template
- Add and reorder sections on a page from a component library, the way Campaign does
- Templates are plain JSON: portable, shareable, versionable, diffable
- Any site can be exported as a new template (zip), so people can build on each other's work
- Pull in other Studio apps (forms, signup, bookings) as components
- Static publish: fast, cheap and close to maintenance-free

**Non-goals (v1)**
- A plugin system or server-side template logic
- Multi-language sites
- E-commerce beyond embedding other Studio apps
- Free-form, pixel-level layout. Layout is section-based on purpose.

---

## 2. Core concepts

| Concept | What it is |
|---|---|
| **Theme** | Design tokens: colours (light/dark), fonts, spacing, radius, max width |
| **Component** | A reusable section type: fields schema + HTML with placeholders + scoped CSS |
| **Section** | One instance of a component on a page, holding its field values |
| **Page** | An ordered list of sections, plus a slug, title and SEO fields |
| **Collection** | A repeating content type (blog posts, team, services) with an item page and a list component |
| **Globals** | Site-wide values: site name, logo, nav, footer, contact details, social links |
| **Template** | A JSON package bundling theme + components + page definitions + optional sample content + assets |

The rule that keeps it simple: **components define fields, pages hold values, and the template only bundles them.**

---

## 3. Template package format

**Decided:** a template is always a **zip**, uploaded the way WordPress themes are (§5a). Share links and the library also serve the same zip. There is no bare-JSON variant.

```
harbour-1.2.0.zip
├── template.json          required: manifest, theme, components, pages (below)
├── screenshot.webp        required: 1200×900, shown on the template card
├── README.md              optional: shown in Template details
├── components/            optional: one JSON file per custom component
│   └── harbour-hero.json
└── assets/                images, fonts and sample media referenced by template.json
    ├── hero.jpg
    └── fonts/
```

The zip may hold one top-level folder (as WordPress allows), which is stripped on install. Components can be inline in `template.json` or in `components/`, and both are merged.

```json
{
  "format": "studiosite/1",
  "id": "com.getstudioapps.templates.harbour",
  "name": "Harbour",
  "version": "1.2.0",
  "author": { "name": "Gavin Melhuish", "url": "https://getstudioapps.com" },
  "license": "MIT",
  "derivedFrom": null,
  "description": "Calm one-page business site with blog",
  "screenshot": "screenshot.webp",
  "tags": ["business", "one-page", "blog", "dark-mode"],
  "requiresPages": ">=1.0.0",

  "theme": { "$ref": "#/themes/default" },
  "themes": {
    "default": {
      "colors": {
        "light": { "bg": "#F4EFE6", "text": "#1E2430", "accent": "#B5562F", "muted": "#6B7280" },
        "dark":  { "bg": "#141B2D", "text": "#E8E6E1", "accent": "#D9774E", "muted": "#9AA3B2" }
      },
      "fonts": { "heading": "Fraunces", "body": "Inter" },
      "radius": "10px",
      "maxWidth": "1120px",
      "spacing": "comfortable"
    }
  },

  "components": [ /* see §4 — bundled custom components */ ],
  "requires": ["core/hero@^1", "core/text@^1", "core/cta@^1", "studio/form@^1"],

  "globals": {
    "siteName": "Harbour Co.",
    "nav": [{ "label": "Home", "page": "home" }, { "label": "Blog", "page": "blog" }],
    "footer": { "text": "© {{year}} {{siteName}}" }
  },

  "collections": [
    {
      "id": "posts",
      "name": "Blog posts",
      "fields": [
        { "key": "title", "type": "text", "required": true },
        { "key": "cover", "type": "image" },
        { "key": "date",  "type": "date" },
        { "key": "body",  "type": "markdown" }
      ],
      "itemPage": "post",
      "sort": "-date"
    }
  ],

  "pages": [
    {
      "id": "home",
      "slug": "/",
      "title": "Home",
      "sections": [
        { "component": "core/hero", "values": { "heading": "Welcome to Harbour", "image": "assets/hero.jpg" } },
        { "component": "core/text", "values": { "body": "We help small businesses…" } },
        { "component": "studio/form", "values": { "form": "contact" } }
      ]
    },
    { "id": "blog", "slug": "/blog", "title": "Blog",
      "sections": [{ "component": "core/collection-list", "values": { "collection": "posts", "perPage": 10 } }] },
    { "id": "post", "slug": "/blog/{{item.slug}}", "title": "{{item.title}}", "template": true,
      "sections": [{ "component": "core/article", "values": { "source": "item" } }] }
  ]
}
```

Notes
- **`requires`** lists components the template expects from the built-in or installed library, with semver ranges. Missing ones are offered for install, or the import fails cleanly with a list.
- **`derivedFrom`** records lineage when a template is built on another (`{ "id": "...", "version": "..." }`), so credit and update hints carry through.
- **Sample content is optional.** On export the user chooses *with content* (a full site copy) or *structure only* (values reset to component defaults).
- **Collections, as built (0.9).** Each collection gives:
  - `id`, `name` and `preset` (`blog`, `guides`, `releases` or `custom`);
  - `path`, which is its index page's address;
  - `sort`, `feed` and `fields`;
  - `indexPage`, and `itemPage`: a page marked `"template": true`, at `<path>/item-template`;
  - optionally `items`, each with `slug`, `status`, `published_at` and `values`.

  Sections refer to a collection by its id. A collection that doesn't check out is left out with a warning; the rest of the template still installs. Export writes collections, and their items when exporting *with content*.
- **`globalsSchema`** lists the owner's own site values (key, type, label), with their values in `globals`. They work as `{{globals.key}}` in any text, in any link (filled in before the address is checked) and in the menu. A site made from the template keeps them.

---

## 4. Components

Components work like Campaign's sections: **+ Add section** opens a palette of big buttons with a symbol each, in tabs by group (0.31), the section's fields open in a pop-up docked on the right (its layouts in one row that scrolls sideways, every picture the same size; 0.32), and the page shows the result live. Sections are reordered by dragging them in the list.

```json
{
  "id": "core/hero",
  "version": "1.0.0",
  "name": "Hero",
  "category": "Headers",
  "icon": "layout-top",
  "fields": [
    { "key": "heading",   "type": "text",     "default": "Your headline here" },
    { "key": "subhead",   "type": "text",     "default": "" },
    { "key": "image",     "type": "image" },
    { "key": "align",     "type": "select",   "options": ["left", "center"], "default": "center" },
    { "key": "buttons",   "type": "list",     "max": 2,
      "fields": [{ "key": "label", "type": "text" }, { "key": "link", "type": "link" }] }
  ],
  "variants": ["image-right", "image-background"],
  "html": "<section class=\"hero hero--{{align}}\">{{#if image}}<img src=\"{{image}}\" alt=\"\">{{/if}}<h1>{{heading}}</h1>{{#if subhead}}<p>{{subhead}}</p>{{/if}}{{#each buttons}}<a class=\"btn\" href=\"{{link}}\">{{label}}</a>{{/each}}</section>",
  "css": ".hero{padding:var(--space-xl) 0;text-align:var(--align)} …"
}
```

**Field types (v1):** `text`, `richtext`, `markdown`, `image`, `gallery`, `link`, `select`, `toggle`, `number`, `date`, `color` (limited to theme colours), `list` (repeater with sub-fields), `collection` (pick a collection), `studioRef` (pick a form, list or booking type from another app).

**Placeholder syntax** is a deliberately small, logic-less subset: `{{field}}`, `{{#if field}}…{{/if}}`, `{{#each list}}…{{/each}}` and `{{globals.siteName}}`. All output is HTML-escaped except `richtext` and `markdown` fields, which are sanitised.

**Core component library (v1)**

| Category | Components |
|---|---|
| Headers | Nav bar, Hero, Page header |
| Content | Text, Image + text, Image, Gallery, Video embed, Quote, FAQ (accordion) |
| Layout | Columns (2–4), Cards grid, Feature list, Divider / spacer |
| Business | Services, Team, Pricing table, Testimonials, Contact details + map link, Logo strip |
| Collections | Collection list, Collection grid, Article (item view) |
| Actions | Call to action band, Buttons |
| Footer | Footer (uses globals) |
| Studio Apps | `studio/form` (Forms), `studio/signup` (Campaign list), `studio/booking` (BookingStudio) |

Components get their colours and type from theme tokens only, as CSS variables. That way any component works in any template, and light/dark mode comes for free.

---

## 5. Building pages and making templates

**Adding pages.** "New page" offers: a blank page, a copy of an existing page, or a page from any installed template's page definitions (e.g. take only the "Pricing" page from another template). Sections can also be copied between pages.

**Saved sections.** A configured section can be saved as a *preset* ("Our standard CTA"), stored as `{ component, values }` and shown in the palette.

**Export as template.** *Site → Export as template* walks through:
1. Name, id, version and description (`derivedFrom` is filled in automatically)
2. Pages to include
3. With content or structure only
4. Include custom components and presets
5. Bundle referenced assets or leave them as URLs

The result is a downloadable `<id>-<version>.zip` in the same format as §3, with a screenshot generated from the home page (replaceable). It can be published to the library as a share link.

### 5a. Templates screen (modelled on WordPress Appearance → Themes)

**Site → Templates** shows installed templates as a grid of cards:

```
┌──────────────────────┐ ┌──────────────────────┐ ┌──────────────────────┐ ┌ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ┐
│   [ screenshot ]     │ │   [ screenshot ]     │ │   [ screenshot ]     │
│                      │ │                      │ │                      │ │        ＋            │
│ Harbour      ACTIVE  │ │ Slate & Rust         │ │ Studio Starter       │     Add template
│ [Customise]          │ │ [Activate] [Preview] │ │ [Activate] [Preview] │ │                      │
└──────────────────────┘ └──────────────────────┘ └──────────────────────┘  ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─
```

- **The active template comes first**, with an *Active* badge and a *Customise* button that opens the theme editor.
- Hovering a card (tapping on mobile) shows **Activate** and **Live preview**. Clicking the card opens **Template details**: a large screenshot, name, version, author, description, tags, README, pages included, components required, and **Delete** (not offered for the active template).
- Search box and tag filter across installed templates.
- An **Update available** banner shows on a card when the library has a newer version.

**Add template** opens two tabs, as in WordPress:
- **Library:** browse getstudioapps.com/templates with Featured, Popular, Latest and tag filters, and one-click Install
- **Upload:** *Upload template* → choose `.zip` → Install now. A result screen shows the import report (§6), then *Activate*, *Live preview* or *Back to templates*.

**Activate vs. new site**, the same split WordPress makes between design and content:
- **Activate** swaps the *design*: theme tokens, components and globals layout. The site's pages, sections, blog posts and media are kept. A section whose component isn't in the new template is mapped to the nearest core component, and anything unmapped is listed for review before confirming.
- **Start a new site from this template** (in Template details) creates a new site with the template's pages and sample content.
- **Add pages from this template** imports chosen page definitions into the current site.

**Live preview** renders the current site's content in the chosen template, without publishing, before you activate.

---

## 6. Trust and safety for shared templates

Templates come from the internet, so they are treated as untrusted data:
- No `<script>`, inline event handlers or `javascript:` URLs in component HTML. A strict allow-list sanitiser runs at import *and* at render.
- CSS is scoped to the component (prefixed by a section class) and stripped of `@import`, external `url()` (except fonts from an allow-list) and `expression()`.
- Studio App embeds (`studio/*`) are the only route to interactivity in v1, and they are first-party.
- An import report shows what was removed before the user confirms.
- **Zip upload checks:** size cap (default 50 MB, configurable), file-type allow-list (`.json .md .webp .png .jpg .jpeg .gif .svg .woff2 .woff`), SVGs sanitised, path traversal (`../`, absolute paths, symlinks) rejected, a limit on file count and unpacked size (zip-bomb guard), and `template.json` validated against the `studiosite/1` schema before anything is written.
- Uploads are **Owner only**.
- Later: signed templates from the official library get a "verified" badge.

---

## 7. Storage (SQLite)

One database per site at `/data/<account>/pages/<site-id>.db`, with uploads beside it in `media/`.

```sql
CREATE TABLE site        (id TEXT PRIMARY KEY, name TEXT, template_id TEXT, template_version TEXT,
                          theme JSON, globals JSON, settings JSON, updated_at TEXT);
CREATE TABLE components  (id TEXT, version TEXT, source TEXT,  -- core | template | custom
                          definition JSON, PRIMARY KEY (id, version));
CREATE TABLE pages       (id TEXT PRIMARY KEY, slug TEXT UNIQUE, title TEXT, seo JSON,
                          is_item_template INTEGER DEFAULT 0, sort INTEGER,
                          status TEXT CHECK (status IN ('draft','published')), updated_at TEXT);
CREATE TABLE sections    (id TEXT PRIMARY KEY, page_id TEXT REFERENCES pages(id) ON DELETE CASCADE,
                          component_id TEXT, component_version TEXT, values JSON, variant TEXT, sort INTEGER);
CREATE TABLE collections (id TEXT PRIMARY KEY, name TEXT, definition JSON);
CREATE TABLE items       (id TEXT PRIMARY KEY, collection_id TEXT REFERENCES collections(id),
                          slug TEXT, values JSON, status TEXT, published_at TEXT);
CREATE TABLE presets     (id TEXT PRIMARY KEY, name TEXT, component_id TEXT, values JSON);
CREATE TABLE media       (id TEXT PRIMARY KEY, path TEXT, mime TEXT, width INT, height INT, alt TEXT);
CREATE TABLE revisions   (id INTEGER PRIMARY KEY, entity TEXT, entity_id TEXT, snapshot JSON, created_at TEXT);
```

The JSON template format maps almost one-to-one onto these tables, so import and export are simple and lossless.

---

## 8. Rendering and publishing

- **Editor preview:** server-rendered, as in Campaign's email editor. The Preact editor sends draft values to `POST /api/v1/preview` and shows the returned HTML in an iframe at desktop, tablet and phone widths. One renderer (Python) serves both preview and publish, so they can never disagree.
- **Publish:** the server renders every published page and collection item to static HTML, one combined CSS file (theme tokens plus the components in use) and optimised images (WebP plus a fallback). Output goes to `/data/<account>/pages/<site-id>/public/`, served by the shared Caddy edge.
- **Incremental:** only pages whose sections, globals or theme changed are re-rendered.
- **Extras generated:** `sitemap.xml`, `robots.txt`, RSS for collections, Open Graph tags, and 404 page.
- **Fonts:** a brand's fonts are files in the site's `assets/fonts/`, listed in the theme's `fontFiles`: a template's own, Google fonts chosen on the Brand screen (downloaded from Fontsource into the install once, then copied to the site: one file per alphabet and style for a variable font, else regular, semibold, bold and an italic) and the brand's own uploads. Each becomes an `@font-face` (with `unicode-range` for Google fonts, so Latin Extended is fetched only by pages that use it); the heading and text fonts' Latin files are preloaded. Visitors never contact Google or a font service. Font files the brand no longer lists are deleted when it's saved and never published.
- **Dynamic bits** (forms, signup, booking availability) are small first-party JS widgets that call the relevant Studio app's API, so pages stay static.

### 8b. Writing, drafts and history (0.18)

- **Writing:** Markdown fields use [Milkdown Crepe](https://milkdown.dev) (MIT), a WYSIWYG editor that
  stores Markdown. It's a chunk of its own, loaded when a post is opened, and is styled by
  `/sites/{id}/writer.css` (the brand's theme, scoped to the editor).
- **Versions** (`versions.py`, the `versions` table): snapshots of a page (title, address, settings,
  sections or visual design) or an item (address, values, status, date). They're kept while editing
  (at most every ten minutes), at publish, and around restores; the 60 newest are kept per target, plus
  the live one.
- **Live version:** each publish records what went out for every page and item, as its `live_version`.
  A page or item whose state differs from it is a *change*.
- **Holding back:** a publish takes the current state of the changes it's given (by default, all that
  aren't held) and the live version of the rest, so unready work never reaches the site.

### 8a. Visual pages (0.10)

Any page except a collection's item page can be **designed visually** with [GrapesJS](https://grapesjs.com) core
(BSD-3-Clause, 0.23.9; not the Studio SDK, which needs a per-domain licence). The section editor stays, and a page
can go **back to sections** at any time (the design is dropped, the sections it started from are kept).

- **Starting:** *Design this page visually* seeds the canvas from the page's sections: static sections become
  their rendered HTML, sections that need the server (header, footer, collection lists, StudioHub parts, the
  article) become **live blocks**.
- **Live blocks:** `<div data-ps-live="core/nav" data-ps-values="{…}" data-ps-variant="…">`. The canvas draws them
  with `POST /sites/{id}/live`; selecting one shows the usual section fields on the right. At preview and publish
  the server renders them like any section.
- **Storage:** `pages.design` holds `{project, html, css}`. `project` is GrapesJS's own data (for reopening);
  `html` and `css` are what's rendered. Both are cleaned on every save: HTML with nh3 (the template allow-list plus
  `button` and `tabindex`), CSS with tinycss2 — only ordinary rules and `@media`, no `html`/`body`/`:root`/`*`
  selectors, no `@import`, `expression`, `javascript:` or escapes, `url()` only to the site's own media and assets,
  and every selector scoped under `.ps-design`. Addresses are stored relative and made absolute only for the canvas.
- **Rendering:** `to_sections(design)` turns the design into `ps/css` and `ps/html` pieces plus the live sections, so
  preview, publish, domains and the quality check need nothing new. Component CSS is included for any `ps-c-…` class
  the design uses.
- **Theme first:** the canvas loads the site's theme and component CSS (`GET /sites/{id}/design.css`), blocks come
  from the component library (`GET /sites/{id}/blocks`), and the style panel offers the theme's colours, fonts,
  sizes, spacing and radius as choices rather than free values, so a visual page still follows the theme.
- **Devices:** desktop, tablet (820px) and phone (390px). Media come from the media library, and uploads go there.
- **Templates:** a template page may carry `design`; import cleans it the same way, export bundles the media it uses.
- **Web build:** the editor is a lazily loaded chunk (~1.1 MB), so the rest of the app stays ~75 KB. No third-party
  requests (GrapesJS's Font Awesome load is turned off).

---

## 9. Studio Apps integration

- Opens as a StudioHub tab at `/pages`. Standalone install also works.
- Sign-in through StudioHub. Roles: **Owner** (theme, publish, domains, export) and **User** (edit content).
- `studioRef` fields list what the user can pick in other installed apps (Forms forms, Campaign lists, BookingStudio booking types). If an app isn't installed, its components are hidden from the palette.
- The site can be served on the business's own domain via the edge, alongside `studio.<domain>`.

---

## 10. Reference build: astrologystudio.online

**Acceptance test for v1:** the astrologystudio.online site currently designed in Kirby can be rebuilt in Pages with no loss of elegance or function, and ships as a starter template (*Product site*).

### Page-by-page mapping

| Kirby page | Kirby blueprint content | Pages build |
|---|---|---|
| Home `/` | Hero with screenshot and two buttons; three schools; highlights; hosted/self-hosted band; closing CTA | `core/hero` (image-right variant, 2 buttons) · `core/cards-grid` (3 cards: schools) · `core/feature-list` (icon, title, text) · `core/columns` 2-up (hosted / self-hosted) · `core/cta` |
| Features `/features` | Feature blocks: heading, text, image or video, left/right | Repeated `core/image-text` (image *or* video field, `side: left/right`) |
| Get started `/get-started` | Hosted card and self-hosted card (heading, text, points, button); FAQ | `core/plan-cards` (pricing table with `price` optional) · `core/faq` |
| Self-host `/self-host` | What you need, one-line installer, what it sets up, guide link | `core/text` · **`core/code`** (copy-to-clipboard command, value from globals) · `core/feature-list` |
| Guides `/guides` | PDF downloads by category, with summary, file size, version, cover, page count, download count | **`guides` collection** (file field) · **`core/download-list`** grouped by category |
| Blog `/blog` | Newest first, image or video header, tags, RSS | `posts` collection (§3) with a **video header** option · `core/collection-list` · `core/article` |
| Releases `/releases` | Hand-written notes, newest first | **`releases` collection** (version, date, notes) · `core/collection-list` (timeline variant) |
| About, Privacy, Terms | Title + blocks | Default page: `core/page-header` + `core/text` |
| Contact `/contact` | Contact form, SMTP, sent to one address | `studio/form` pointing at a Forms *Contact* form (Forms handles delivery, spam protection and storage) |
| Header / footer | Logo, nav, **Log in** and **Start free** to the app; footer links, GitHub | `core/nav` with button links · `core/footer` from globals |

### What this adds to the design

1. **General collections in v1, not just the blog.** Guides and Releases need their own fields, so v1 ships collections as a general feature, with *Blog* as the preset most sites start from. (This replaces "more collection types" in v1.x.)
2. **Custom globals.** Owners can add their own site-wide values, and every template can use them as placeholders: `{{globals.appUrl}}`, `{{globals.signupPath}}`, `{{globals.installerCommand}}`, `{{globals.hostedLimit}}`. Changing the daily limit stays one edit, as in the Kirby version.
3. **File field and download tracking.** Collections can hold a downloadable file, and Pages shows its size and page count (PDF). Downloads go through a small `/dl/<id>` endpoint that counts them before redirecting to the static file, the only non-static route besides forms.
4. **Longer forms come from Forms (decided; 0.19 added a built-in contact form).** Pages has no form builder. The `studio/form` component picks a Forms form and shows it on the page, and Forms owns validation, spam protection, storage, notifications and hand-off to Campaign or ClientStudio. A plain contact form (name, email, message) is built in since 0.19. Without Forms connected, the form component is hidden from the palette.
5. **Analytics as a setting, not a template script.** Site settings → Analytics: *None*, *GoatCounter* (URL), *Plausible* or *Umami*. Pages injects the vetted snippet itself, so the no-scripts rule for templates (§6) still holds, and download and button events are wired automatically (e.g. `start-free`).
6. **Video headers.** The image fields used for heroes and post headers accept a video (MP4/WebM with a poster image), muted autoplay only when the visitor hasn't asked for reduced motion.
7. **Custom domains in v1.** The site has to be served at `astrologystudio.online` with `www` redirected. Pages hands a site file to the shared Caddy edge (`studioapps site add`), the same mechanism the Kirby installer uses. That closes open question 4.

### What "as elegant and functional" means in practice

These are the v1 quality bar, checked against the Kirby build:
- **Typography and spacing** come from the theme's type scale and spacing tokens, with fluid sizes (`clamp()`), so pages look composed at every width without per-section fiddling
- **Light and dark** follow the visitor's setting, with a toggle, using the Studio linen/navy tokens by default
- **Images** get responsive `srcset` in WebP/AVIF with set dimensions (no layout shift), lazy loading below the fold and editable alt text
- **No JavaScript needed** to read any page. JS is limited to the dark-mode toggle, copy button, FAQ accordion (built on `<details>`) and embeds
- **Targets:** Lighthouse 95+ for performance, accessibility, best practices and SEO, and passing WCAG 2.2 AA contrast in both modes
- **SEO parity** with the Kirby plan: sitemap, canonical URLs, per-page meta and share images, RSS for each collection, and `www` redirect
- **Editing** is at least as easy as Kirby's Panel: every page the site has is editable in the same section editor, with live preview

### Status (0.9)

The structure is built as **Product site 0.3.0**, made by `scripts/product_site.py` from a content dictionary:
- **Pages:** Home, Features, Get started, Self-host, Guides, Blog, Releases, About, Contact, Privacy and Terms.
- **Collections:** Guides, Blog and Releases.
- **Site values:** `appUrl`, `signupPath`, `loginPath`, `hostedLimit`, `installerCommand`, `footerText` and `copyright`.

astrologystudio.online is the same generator given the Kirby build's starter words. It's a separate template (`astrologystudio-online-0.9.0.zip`, kept outside this repository).

**Checked:**
- Every page passes the quality bar (Lighthouse 95+ on mobile and desktop, no axe violations in light or dark, at 1280 and 390 px).
- Rolled out on Docker with the real installer and shared Caddy, through the app's own screens: install the template, start the site, set its address and domain, publish. The `www` name redirects, the installer command copies, and **Start free** goes to the app.

**Still yours before launch:**
- Real screenshots in place of the placeholder images.
- The Privacy and Terms text.
- The guides (PDFs) uploaded to the Guides collection.
- A Forms contact form chosen on the Contact page.
- DNS for `astrologystudio.online` and `www`.

### Migration

**Decided:** astrologystudio.online is rebuilt on Pages rather than launched on Kirby, so no Kirby licence is needed and the Kirby iterations stop. Any copy already drafted for the Kirby site is re-entered by hand or pasted in as Markdown. A Kirby importer is dropped from the plan.

**Launch dependency:** the Contact page needs Forms, so Forms' form embed and submit API must be ready, at least for a simple contact form, by the time astrologystudio.online goes live.

---

## 11. v1 scope and later

**v1**
- Theme editor (tokens only), core components (including code, download list, plan cards), pages, sections, presets
- **Collections** with the **Blog** preset (decided for v1): list/grid/timeline and article components, categories and tags, RSS, drafts and scheduled-date-aware publish. Plus custom collections (Guides, Releases)
- Custom globals, file fields with download counts, video headers
- Static publish, custom domains through the shared Caddy edge
- Analytics setting (GoatCounter, Plausible, Umami)
- Templates screen (WordPress-style grid, details, live preview, activate) and zip upload/export
- 3 starter templates, one of them **Product site** (the astrologystudio.online build)
- Studio embeds: form and signup

**v1.x**
- Template library site and in-app browser
- Booking embed, revisions UI

**After 1.0 (agreed 30 Nov 2026)**
- Fuller Forms integration: Forms gains a schema endpoint, a token endpoint and CORS (§16), and Pages draws simple forms in the site's own theme. Forms with steps, conditions, file uploads or a captcha keep Forms' frame.
- Sites' own domains behind StudioHub.
- **Multiple websites, working like Ledger's companies (asked 2 Dec 2026).** Each site already has its own
  folder and database (`sites/<id>/site.db`), domain, people and roles; what's missing is the UI:
  - a site switcher in the app bar, showing the site you're in;
  - **Settings → Sites** (owners): list the sites, create one (blank or from a template), rename it, and
    delete it with an "are you sure" warning that it's permanent (its published files and domain go too);
  - the last site you used opens next time, per person.

**Later**
- Custom component editor in-app (HTML/CSS with live field schema)
- Signed or verified templates
- Per-page password protection

---

## 12. Stack

Same stack as Campaign, Ledger and Forms, so code, conventions and UI carry across.

| Layer | Choice |
|---|---|
| Backend | Python 3.12+ (tested to 3.14), **FastAPI**, Uvicorn |
| Storage | **SQLite**, no ORM (plain SQL with a small migrations runner, as Campaign does), WAL mode |
| Front end | **Preact** SPA built with esbuild, served by FastAPI as static files |
| Rendering | A small logic-less placeholder renderer in Python (`studioapps/pages/render/`), implementing exactly the §4 syntax. It's written in-house rather than as Jinja, so templates can't execute anything |
| Sanitising | `nh3` (Rust-backed HTML sanitiser) for component HTML and rich text. `tinycss2` for component CSS scoping and stripping. `markdown-it-py` for markdown fields |
| Images | Pillow (with AVIF support) for WebP/AVIF variants and `srcset` sizes. `pypdf` for PDF page counts |
| Zip handling | Standard `zipfile` behind a checked extractor (§6 rules) |
| Tests | pytest for the API and renderer. Playwright for editor flows and publish snapshots |
| Container | One image, `ghcr.io/studioappsorg/pages:<version>`, with `/data` as its only volume |
| Licence | MIT, © Gavin Melhuish |

The UI is the Studio standard: logo top left, one horizontal top toolbar for every section, resizable side panels, and linen (light) and navy (dark) colours. Panel widths and last-used tabs are remembered locally.

**Simple first (0.40).** The page editor has one bar (the page's menu, Posts, Manage; Preview, Publish) and one panel on the right, which is always the section being worked on. It opens on the last page and section worked on, or the navigation bar. There are no How to panels. What most sites never need is behind *Show advanced tools* in the Manage menu: a choice kept for each person (`tools.py`), on by default where a site already uses any of it. Hiding is only tidying: access is decided by role, as before.

**One Manage button (0.39).** The bar holds **Pages** and **Posts**, then **Manage**: Messages, Design, Settings and, on its own install, Owner. The button carries the count of new messages, and reads as the section you're in.

**Simple at first glance (0.28, stage 1 of 3).** The top bar has five sections: **Pages · Posts · Messages · Design · Settings**. Design holds Templates, Brand, Sections (the Library) and Media as tabs; Settings holds Site, Menu, Visits, People and Email first, then Site values, Studio Apps, Connections, Redirects and Hooks. Every tab has its own address. Screens use the shared kit (`@studioapps/ui`): *What to do next* on the left, numbered *How to* on the right, and a window that doesn't scroll. **Stage 2 (0.29)** makes each Settings and Design tab fit without scrolling: long forms become a list of parts, each line saying how it's set and opening the form in a pop-up (`parts.tsx`: `PartList`), lists become rows paged to the window (the kit's `Pages`), and card grids page the same way (`GridPages`). **Stage 3 (0.30)** reworks the page editor and Posts on the kit's `Workspace`. In the editor, the page's sections are the left panel and How to the right. A section opens in `SidePop`, docked on the right over How to, so the preview stays visible. Page settings and the list of pages are pop-ups. In Posts, the left panel holds the collection choice and the paged posts (`GridPages` works in a side panel too). Writing is full width with a Write | Preview switch, and Post settings is a pop-up.

---

## 13. Repository and development

**Repo:** `github.com/studioappsorg/pages`, developed on version branches (`0.1.0-Dev` …) merged to `main` and tagged per release, as with Campaign.

```
pages/
├── .vscode/
│   ├── launch.json          "Run Pages" — one press of play
│   ├── tasks.json           dev-setup + web watch (pre-launch)
│   └── settings.json
├── server/
│   ├── pyproject.toml
│   └── pages/
│       ├── __init__.py      version
│       ├── main.py          FastAPI app, static SPA, published-site dev server
│       ├── config.py        PUBLIC_URL, DATA_DIR, SMTP-less (forms via Forms)
│       ├── db/              schema.sql, migrations/, queries
│       ├── api/             routers: sites, pages, sections, components, collections,
│       │                    items, media, templates, globals, publish, preview, auth, dl
│       ├── render/          placeholder parser, renderer, theme → CSS variables
│       ├── templates/       zip import/export, validation (studiosite/1 JSON Schema)
│       ├── sanitise/        HTML, CSS, SVG, zip checks
│       ├── publish/         static build, incremental cache, sitemap, RSS, edge site file
│       ├── integrations/    forms.py, campaign.py, studiohub.py
│       └── cli.py           `pages` command
├── core-sections/           the built-in section types: a folder each (type.json, HTML, CSS, variations/)
├── core-libraries/          known script libraries, pinned, with licences
├── starter-templates/       product-site/, business/, blog/ (each a template folder, zipped at build)
├── web/                     Preact SPA (editor, templates screen, settings)
│   ├── package.json
│   ├── scripts/build.mjs    prints plain [watch] build started/finished lines
│   └── src/
├── scripts/dev-setup.mjs    creates .venv, installs server + web deps
├── install/install.sh       one-line installer (served at getstudioapps.com/pages)
├── docs/                    integrations.md, template-format.md, components.md
├── Dockerfile
└── .github/workflows/       ci.yml, release.yml (GHCR image on tags)
```

**One press of play (VS Code Run and Debug):**
- The `Run Pages` launch config has a pre-launch task that runs `dev-setup` (only does work the first time) and then `web: watch`. The task finishes when the build prints `[watch] build finished`.
- Uvicorn runs inside the debugger in the Debug Console, with no second terminal. `serverReadyAction: openExternally` opens the browser at `http://localhost:8040`.
- In dev, the published site is served from the same process at `http://localhost:8040/site/` (no Caddy needed), with a publish on every save, so you can watch the live result.
- `tzdata` is a dependency, as Forms learnt on Windows.
- With dev data in `./.data/`, a sample site is created on first run from the *Product site* starter template.

Works on macOS (your Studio Apps machine) and Windows.

---

## 14. Install, edge and StudioHub

Built in 0.8. The full instructions are in `docs/install.md`.

**Installer:** `curl -fsSL https://getstudioapps.com/pages | sudo bash`, following the shared pattern:
- Installs Docker if needed, and the shared Caddy: the `studioapps` command from studio-edge, pinned by version and SHA-256, then `studioapps edge ensure`.
- Installs to `/opt/studioapps/pages`, with `compose.yml`, `.env`, `pages.caddy` and `data/`. The app has no ports of its own: it joins the `studioapps` network as `pages-app` and trusts forwarded addresses from `172.31.250.2` only.
- Adds Pages' own address to the edge (`studioapps site add pages`). The first person to open it becomes the owner.
- Adds the `pages` command, a daily backup and the domain hook.
- Running it again keeps all settings and content and updates to the installer's pinned release. It supports `--dry-run` and `--yes`, as the other installers do.

**Published sites and the edge (decided in 0.8):**
- Adding a domain in *Settings → Site → Domain* writes `data/edge/pages-sites.caddy`, one block per site, with `www` (or the bare name) redirected if chosen.
- The app runs in a container and can't change the edge itself. A systemd path unit on the server runs `pages apply-domains`, which calls `studioapps site add pages-sites` and writes the outcome back for the domain card (*Being set up*, *Live*, or Caddy's message).
- **The app serves each site's published files itself**, chosen by the Host header, rather than Caddy reading Pages' folders. The edge's compose file belongs to studio-edge, so mounting app folders into it isn't possible. This also keeps `/dl/<id>` counting identical to development. Caddy still does HTTPS, HSTS and compression.
- At a site's domain, only its published files, `/dl/<id>/` and `/_ps/health` are reachable, never the editor or API. Form posts go to Forms (§16).
- The domain card checks DNS (A/AAAA against the server's IP) and recognises Cloudflare's proxy, advising SSL set to *Full (strict)*.
- Behind StudioHub, sites' own domains need the hub's help (hub-installed containers change name on update). Until then the card says so.

**StudioHub:**
- The same contract as Campaign (`hub.py`): `STUDIO_HUB=on` and `STUDIO_BASE_PATH=/pages`. `X-Studio-*` headers are believed only from `STUDIO_GATEWAY_IPS`, and `/_studio/` calls must carry the hub's EdDSA-signed token. Endpoints cover the manifest, health, provision, people, sync, and moving local logins over.
- Each hub account has its own Pages data folder, `<hub data>/<username>/pages/`. It is created, migrated and given the sample site the first time it's used.
- The hub signs people in and gives the role (`owner` or `user`). Pages' own sign-in, setup and logout are switched off, and the hub's bar (`/_hub/bar.js`) replaces the account menu.
- The catalogue entry is added to studio_hub after the first image is on GHCR (`docs/install.md`).

**CLI (`pages` inside the container, wrapped by the server's command):** `status`, `logs`, `update`, `backup` (SQLite online backup plus every file, one `.tar.gz`), `restore` (with the app stopped; archive names checked), `sites`, `publish <site>|--all`, `reset-password`, `template install <zip>`, `apply-domains`.

---

## 15. API

All under `/api/v1`, JSON, cookie session plus CSRF for the SPA, and bearer tokens for automation. Owner-only routes are marked **O**.

| Area | Endpoints |
|---|---|
| Auth | `POST /auth/login/start` · `POST /auth/login` · `POST /auth/login/code` · `POST /auth/login/passkey` · `POST /auth/logout` · `GET /auth/me` · `POST /auth/forgot` · `POST /auth/link` · `/me/security` · `/me/look` · `/install/…` (owners; see [standalone.md](standalone.md)) |
| Sites | `GET /sites` · `POST /sites` **O** (blank or from template) · `GET/PATCH /sites/{site}` · `DELETE /sites/{site}` **O** |
| Theme & globals | `GET/PUT /sites/{site}/theme` **O** · `GET/PUT /sites/{site}/globals` · `GET/PUT /sites/{site}/globals/schema` **O** (custom globals) |
| Pages | `GET/POST /sites/{site}/pages` · `GET/PATCH/DELETE /sites/{site}/pages/{page}` · `POST …/pages/{page}/duplicate` · `PUT …/pages/order` |
| Sections | `POST /sites/{site}/pages/{page}/sections` · `PATCH/DELETE …/sections/{id}` · `PUT …/sections/order` · `POST …/sections/{id}/copy` (to another page) |
| Components | `GET /components` (palette: core + template + installed, filtered by installed Studio apps) · `GET /components/{id}` |
| Presets | `GET/POST /sites/{site}/presets` · `DELETE …/presets/{id}` |
| Collections | `GET/POST /sites/{site}/collections` **O** · `PATCH/DELETE …/collections/{c}` **O** · `GET/POST …/collections/{c}/items` · `GET/PATCH/DELETE …/items/{id}` |
| Media | `POST /sites/{site}/media` (upload, makes variants) · `GET /sites/{site}/media` · `PATCH/DELETE …/media/{id}` (alt text, folder, delete) · `GET/POST …/media-folders` · `PATCH/DELETE …/media-folders/{id}` · `GET/PUT …/dark-images` (an image's version for dark mode) |
| Templates | `GET /templates` · `POST /templates/upload` **O** (zip, returns import report) · `POST /templates/install` **O** (`{url}` or library id) · `GET /templates/{id}` · `DELETE /templates/{id}` **O** · `POST /sites/{site}/activate` **O** (`{template, mapping}`) · `POST /sites/{site}/activate/plan` (dry run: unmapped sections) · `POST /sites/{site}/export` **O** (options → zip) · `POST /sites/{site}/pages/import` (pages from a template) |
| Preview | `POST /sites/{site}/preview` (`{page, overrides}` → HTML) · `GET /sites/{site}/preview/template/{id}` (live preview of another template) |
| Publish | `POST /sites/{site}/publish` **O** (`{full?}`) · `GET /sites/{site}/publish/status` · `GET /sites/{site}/publish/history` |
| Domains | `GET /sites/{site}/domain` · `PUT/DELETE /sites/{site}/domain` **O** (`{domain, redirectOther}`) · `POST …/domain/check` **O** (DNS) |
| Analytics setting | `GET/PUT /sites/{site}/analytics` **O** |
| Downloads | `GET /dl/{item}` (public: count, then 302 to the static file) · `GET /sites/{site}/downloads` (counts) |
| Integrations | `GET /sites/{site}/integrations` (address, whether a key is saved, last check; never the key) · `PUT /sites/{site}/integrations/{app}` **O** (`{url, key?}`, then checks) · `POST …/integrations/{app}/check` **O** · `GET …/integrations/forms/forms` · `GET …/integrations/campaign/lists` |
| Health | `GET /health` (public, returns only `{status, version}`; no user data, learnt from ephemeralREST) |

---

## 16. Forms and Campaign contract

The astrologystudio.online launch depends on this. Full details are in `docs/integrations.md`.

**Connecting (per site, owners):** *Settings → Studio Apps* takes each app's address and an API key made in that app (read access is enough). Pages checks it with `GET /api/v1/me`. The key stays on the server: it is never sent back to the browser, never exported with a template and never written into a published page. With StudioHub (0.8) the hub sets the connection up instead.

**Decided in 0.7: Forms forms are embedded in Forms' own frame** (open question 4). Pages renders an `<iframe>` of `<Forms>/f/<slug>?embed=1`, plus a few lines of first-party script that let the frame grow to fit the form (Forms posts its height; only messages from that frame and Forms' origin are listened to), and a plain link to the form's own page. This uses what Forms 1.0 already offers, so nothing waits on Forms. It also means:

- Forms keeps everything it already does well: steps, conditions, file uploads, captcha challenges, field errors and its timing token, which a static copy baked into a page would let expire.
- Changes to a form show on the site at once, with no republish and no change notifications.
- Without JavaScript the frame still shows the whole form at its starting height.

The cost is that the form uses Forms' theme rather than the site's. Matching it is left to the form's theme in Forms for now.

**Later: native rendering.** Drawing a form directly in the site's theme needs three additions in Forms. Pages would then use them for simple forms and keep the frame for the rest:

| Need | Forms endpoint (to add) |
|---|---|
| A form's definition to render | `GET /api/v1/forms/{id}/schema` → fields, submit label, consent text, honeypot name |
| A fresh timing token when the page loads | `GET /f/{slug}/token` (CORS for the site's origin) |
| Submit in place and show field errors | CORS on `POST /f/{slug}` with `Accept: application/json`, and `_redirect` for no-JS thank-you pages on the site |

**Campaign signup (works today).** The *Newsletter signup* section is a plain HTML form in the site's own theme. It posts to Campaign's public signup address, `<Campaign>/a/<account>/f/<list>`, with `email`, optional `first_name`/`last_name`, and Campaign's honeypot field `website`. Campaign handles double opt-in, rate limits and suppressions. Afterwards people see Campaign's thank-you page, or the page set in the list's signup settings. The list picker warns when a list's signup form is switched off.

Without an app connected, its section is left out of the palette. Sections already on a page publish nothing, and the editor's preview says what's missing.

---

## 17. Iterations

Each iteration ends with passing tests, a tagged release, a zip and a short changelog.

| Version | Delivers |
|---|---|
| 0.1 | Repo, FastAPI + SQLite schema and migrations, Preact shell with Studio top toolbar and light/dark, VS Code one press of play, placeholder renderer, a page rendered from hand-written JSON |
| 0.2 | Owner setup and login (sessions, CSRF). Pages and sections: section editor (palette, drag to add/reorder, side-panel fields), server-rendered live preview at three widths, core content and layout components |
| 0.3 | Theme tokens and the theme editor, globals and custom globals, presets, media library with image variants and alt text |
| 0.4 | Template format: zip import with validation and sanitising, export, Templates screen (cards, details, live preview, activate with section mapping), 1 starter template |
| 0.5 | Collections: Blog preset (list/grid/article, categories, tags, video headers, RSS), custom collections (Guides with file field and download counts, Releases with timeline) |
| 0.6 | Static publish (incremental, sitemap, robots, Open Graph, 404), analytics setting, dev site server, Lighthouse and accessibility checks in CI |
| 0.7 | Studio Apps connections; Forms form embed (Forms' frame, fits itself) and Campaign signup (native, in the site's theme), §16 |
| 0.8 | Installer on the shared Caddy (studio-edge), Docker image on GHCR, sites on their own domains (served by the app), CLI, backup/restore, StudioHub support (base path, gateway sign-in, signed hub calls, per-account folders) |
| 0.9 | *Product site* 0.3.0 (eleven pages, three collections, site values); Command and Plans sections; templates carry collections and site values; astrologystudio.online built from it and rolled out on a test install; fixes from that. The real server rollout follows as 0.9.x |
| 0.10 | Visual pages with GrapesJS core (§8a): seeded from sections, live blocks for server parts, theme-locked styles, cleaned and scoped HTML/CSS, rendered through the same pipeline, carried by templates; back to sections any time |
| 0.11 | The brand (Settings → Brand): logo, four colours with the dark set made in OKLCH and contrast-checked, presets, button style, visitors' light/dark switch. The next iterations follow [sections-design.md](sections-design.md) |
| 0.12 | Section types with layouts (variations): a folder per type in `core-sections/`; layouts with their own HTML, CSS and fields; layout picker drawn with your content; new Hero and Call to action layouts |
| 0.13 | Elements (`{{> buttons}}`, logo, menu, mode, icon) and 104 icons; known libraries (jQuery, Alpine.js, Swiper, GLightbox, Motion) served from the site; section scripts; Gallery, Slider and Tabs sections; scroll reveal |
| 0.14 | Library screen; section packs (new types and layouts) with review, script approval and the brand rule, on or off per site, updates; export a type or layout as a pack |
| 0.15 | Connections to APIs (encrypted keys, allowed paths, cache, limits); `ps.api` and `ps.fetch`; From an API section filled at publish, refreshed hourly or daily; ephemeris stand-in and Sky today example |
| 0.16 | Section builder: GrapesJS for one section, brand values only, content linked to fields (text, pictures, links, repeat, show/hide), elements, light and dark side by side; Your sections pack; new section types |
| 0.17 | Blogs: blog pages (collection, category or tag), category and tag pages, the Posts section (cards, alternating, featured, list) with page links drawn in the browser from a posts index, author field |
| 0.18 | Writing editor for posts (Milkdown Crepe, MIT; Markdown stored); posts named as posts; Publish lists changes to choose from; drafts held back from publishing; history of pages and posts with see and restore |
| 0.19 | Redirects (automatic when live addresses change, your own in Settings; 301s, `_redirects` and forwarding pages); Contact form section, Messages, email through any SMTP server |
| 0.20 | The new name, Pages (`studioapps.pages`, StudioApps.org naming); Search section with an index written at publish; per-site roles (manager, editor, author) and Settings → People; hooks (published, message, saved; signed; a zip of the published site); packs add field types and hooks |
| 0.21 | Polish 1: the Google Fonts catalogue from Fontsource (searchable picker with samples; chosen fonts downloaded once and published with the site, Latin and Latin Extended, variable where there is one); the brand's own fonts uploaded (TTF and OTF converted to WOFF2); all 2,502 Lucide icons and Font Awesome Free's 609 brand icons as plain SVG, with a searchable picker; layers in the section builder rooted in the section, with field badges |
| 0.22 | Polish 2: the brand's style (heading weight and spacing, labels, cards, picture corners, icons, light or dark feature sections) as variables every section follows; ready-made brands as cards drawn in their own style; the Studio Ink, Mono and Stone brands; Stats, Team, Testimonials and Logos section types |
| 0.23 | Polish 3: new layouts (cards, features, hero, page header, questions, footer with social links, plans with a monthly or yearly switch, post headers with reading time, text-only posts); sections enter as they scroll into view (fade, rise, slide; staggered; never with reduced motion); the Service business and Consultant starters on Studio Ink and Studio Stone |
| 1.0 | astrologystudio.online live; 3 starter templates; docs (template format, component reference, user guide) |

---

## 18. Open questions

**Decided:** on Activate, sections whose component the new template lacks keep their component (styled by the new theme), and can optionally be switched to one of the new template's components. Templates are zips uploaded and shown WordPress-style. The blog is in v1. The name is StudioApps.org Pages, at `/pages`. Custom domains are in v1 (needed for astrologystudio.online). astrologystudio.online is built on Pages, not Kirby. Longer forms come from Forms; a simple contact form is built in (0.19).

2. Should component versions in a site auto-upgrade on minor bumps, or always pin until the user opts in?
3. Should "structure only" export keep component *default* text, or blank everything?
4. ~~Should the Forms form embed render server-side at publish or as a widget?~~ **Decided (0.7):** Forms' own frame for now, with native rendering later once Forms has the schema, token and CORS additions (§16).
