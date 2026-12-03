# Pages and Ycode: the gaps

*3 December 2026. Pages 0.20.0, compared with Ycode at commit `94596e2` (27 Nov 2026) and its documentation.*

## What Ycode is

Ycode is an open-source visual website builder and CMS, an alternative to Webflow and Framer. It's MIT licensed, about 307,000 lines of TypeScript (Next.js), and runs on Vercel with Supabase, or as Ycode Cloud.

Designers build pages from a layer tree on a canvas, with CSS-level design controls that differ by breakpoint (desktop, tablet, mobile). They then hand content editing to clients, who use an "Editor" role that can't change layout or design.

Pages is aimed at the business owner, not a designer. Sections can't break and always follow the brand. So this list separates:

- **real gaps** that would make Pages more capable without losing what it is;
- **deliberate differences** to leave alone.

## Gaps worth closing

Each gap gives what Ycode has, what Pages has, a suggestion and an effort. Effort is in Pages iterations (about one 0.x release each).

### 1. Editing on the canvas

- **Ycode:** click any element in the live preview to select it. Edit text in place, drag to reorder and nest, select several at once. There's a page dropdown, save status, keyboard shortcuts, undo, and buttons to view the page at desktop, tablet and mobile size.
- **Pages:** sections are edited through fields in a side panel next to the preview. Only the section builder (GrapesJS) works on a canvas.
- **Suggestion:**
  - Click text in the preview to edit it in place (Milkdown/ProseMirror, already in Pages). Click an image to replace it.
  - Click a section to select it, then use a floating toolbar to change its layout, move, duplicate or delete it.
  - Drag sections in the preview (SortableJS, MIT). Add "+" buttons between sections.
  - Undo and redo across the editor. Desktop, tablet and phone preview buttons.
  - The fields panel stays for anything that isn't visible text.
- **Effort:** 2–3. The same gap as the Wix comparison, and the biggest one for ease of use.

### 2. More languages

- **Ycode:**
  - Languages with regional codes, and translating on the canvas.
  - Translated rich text, collection items, SEO and per-page code.
  - Per-language addresses, hreflang, a language selector element, and translations published with the rest.
- **Pages:** one language per site.
- **Suggestion:**
  - A site has languages; each page, section and post has a translation per language, falling back to the main language.
  - Addresses use `/fr/…`. hreflang and the sitemap list every language. A language-switcher element goes in the nav.
  - Search gets one index per language.
- **Effort:** 2. Wait until a real site needs it (Canada, Belgium and Switzerland sites will).

### 3. Richer collections

- **Ycode:**
  - Field types include references to another collection (one or many), a count of items referring to this one, email, phone, audio and documents, and several images in one field.
  - Lists filter on any field with operators (is, contains, greater than, is empty…) and sort by any field, by hand or randomly.
  - Item pages bind fields with format presets and get next and previous links.
- **Pages:** the blog's fields, categories and tags, and lists by category or tag with paging. Field types include gallery, file and video, but no references.
- **Suggestion:**
  - Add `reference` and `references` fields, such as a post's author or a project's services.
  - Add email and phone fields, and next and previous links on item pages.
  - The Posts section gets a filter (any field, a few operators) and sorting (date, title, a field, by hand).
  - A count of items referring to this one comes later.
- **Effort:** 1–2.

### 4. Reusable blocks

- **Ycode:** components are made from any selection and used on many pages, and editing the original updates every copy. Each copy can have its own text, image, link, icon and visibility, and there are variants.
- **Pages:** presets are copied when used, so changing one doesn't change the pages it's on. Header and footer are site-wide.
- **Suggestion:**
  - "Save as a shared section": the same section, linked, on any number of pages.
  - Edit it once and every page changes. "Unlink" makes a copy to change on its own.
  - Per-page changes (a different heading, say) come later, if they're needed.
- **Effort:** 1.

### 5. Fonts

- **Ycode:** the whole Google Fonts catalogue with a live preview in the picker, uploaded fonts (TTF, OTF, WOFF, WOFF2), and system font stacks.
- **Pages:** a short built-in list, plus fonts a template brings.
- **Suggestion:**
  - The whole Google catalogue from Fontsource (MIT), served from the site itself, not Google's servers, for privacy and speed.
  - A searchable picker with samples.
  - Uploaded WOFF2 fonts for a brand's own licensed typeface.
- **Effort:** 1, together with icons (the full Lucide set and Font Awesome Free's brand icons). Already on the polish list.

### 6. Custom code and embeds

- **Ycode:**
  - Head and body code for the whole site and for each page.
  - An HTML embed element that runs in a sandboxed, auto-resizing frame, so it can't affect the page around it.
- **Pages:** neither. Sections and connections cover most needs, but not a chat widget, a verification tag or an unusual analytics script.
- **Suggestion:**
  - Settings → Code for the head and body of every page, and the same in Page settings for one page. Managers only, with a clear warning.
  - An **Embed** section that runs pasted HTML in a sandboxed frame, as Ycode does.
- **Effort:** 0.5–1.

### 7. AI: an MCP server and an agent

- **Ycode:**
  - An agent in the editor that builds pages, sections and collection content from a chat. It runs on your own Anthropic, OpenAI, Gemini or xAI key, with undo per turn and nothing live until you publish.
  - An MCP server so Claude, ChatGPT, Cursor and others can build and edit a site, including importing HTML section by section.
- **Pages:** neither. Its API covers everything the app can do, but it's for signed-in sessions only.
- **Suggestion:**
  - **First, API keys and an MCP server.** Each key is scoped to one site and one role (access.py already has the rules). The MCP tools cover pages, sections, posts, media, the brand and publishing. Changes stay drafts until published.
  - **Then the agent**, with the owner's own key. It can follow once the MCP tools exist, because it uses the same tools.
- **Effort:** 1 for keys and MCP, 1 for the agent.

### 8. Media

- **Ycode:** folders, image optimisation, and media used in collection fields.
- **Pages:** one media library (with alt text, sizes, responsive WebP), no folders.
- **Suggestion:** folders, search, a "where it's used" list, and cropping with a focal point (Cropper.js, MIT). Stock photo search (Openverse; Unsplash or Pexels with a key) fits here too.
- **Effort:** 1.

### 9. Webhooks

- **Ycode:**
  - Events: form submitted, collection item created, updated and deleted, and site published.
  - Filters by resource, HMAC-SHA256 signing, retries, and a test.
- **Pages:** hooks for published, message and saved, signed, tried once, with a test.
- **Suggestion:**
  - Add events for a post created, changed, published or deleted.
  - Add a filter by collection.
  - Retry with back-off (three more tries over about an hour), with a delivery log.
- **Effort:** 0.5.

### 10. Imports

- **Ycode:** pasting from the Webflow Designer and Figma (with a plugin), migrating a Webflow site, Airtable syncing into collections, and importing HTML through MCP.
- **Pages:** importing templates and section packs, and exporting a site as a template.
- **Suggestion:**
  - Low priority for small businesses.
  - A CSV import into a collection is the useful one (products, team, services).
  - WordPress posts (WXR) would help people moving from WordPress.
- **Effort:** 0.5 each.

### Smaller items

- **Backup and restore in the app.** Ycode backs up and restores from the app, encrypted, and moves projects between instances. Pages has nightly backups from the installer, and template export. An owner's **Settings → Backups** (make one, download it, restore it) would close the gap.
- **Security headers.** Ycode sets them from settings. Pages' own hosting sends fixed, strict ones. An editable list for other hosts (`_headers`) would help Netlify and Cloudflare sites.
- **A map section.** Ycode has Google Maps and Mapbox. Pages could do an OpenStreetMap section (Leaflet, BSD) with no key.

## Deliberate differences: leave these alone

- **Element-level design controls** (flex, grid, sizing and spacing per breakpoint, CSS inheritance tooltips). They're Webflow's power and the reason Webflow sites need designers. Pages' sections are responsive by design, so the owner can't break a layout. At most, add per section: hide on phone or desktop, a few spacing steps, and a background choice from the brand.
- **Interaction timelines** (GSAP tweens on click, hover, scroll and load). Offer a handful of entrance effects per section (fade, rise, slide), honouring reduced motion. That's 90% of the value.
- **A designer and client split.** Ycode's Designer and Editor roles exist because designers build and clients edit. Pages' owner, manager, editor and author roles already cover a small business and anyone who helps it.
- **Vercel and Supabase.** Pages' Docker and SQLite install, and static output for any host, is a strength for the people it's for.

## Where Pages is ahead

- **Site search** (Ycode has none).
- **Dark mode** for every site, with a switcher.
- **A quality and accessibility check** on publish, and accessible markup from every section.
- **Automatic redirects** when a page or post moves (Ycode's are manual).
- **Writing:** a Markdown editor with drafts, history, hold-back, scheduled publishing and RSS.
- **An author role** for writers who can't publish.
- **Running it:** one Docker container and SQLite, with no outside services.
- **Static output** on any host, with `_redirects` and forwarding pages.
- **The other StudioApps:** Campaign signups, Forms, and StudioHub sign-in, with Ledger, BookingStudio and ClientStudio to come.
- **Size:** about 38,000 lines, which one person can keep in their head.

## Suggested order after 1.0

| Release | Work | From this list |
|---|---|---|
| Polish | Google fonts and uploads, Lucide and Font Awesome brand icons | 5 |
| 1.1 | Several websites, like Ledger's companies | (design.md §11) |
| 1.2–1.3 | Editing on the canvas | 1 |
| 1.4 | Collections: references, filters, sorting, next and previous | 3 |
| 1.5 | Shared sections; custom code and the Embed section | 4, 6 |
| 1.6 | API keys and an MCP server; better webhooks | 7, 9 |
| 1.7 | Media folders, cropping, stock photos; backups in the app | 8, smaller |
| Later | The AI agent; more languages; imports | 7, 2, 10 |

Each piece reuses open-source projects (Fontsource, Lucide, Font Awesome Free, SortableJS, Cropper.js, Leaflet), pinned and listed in the third-party notices as core-libraries are now.
