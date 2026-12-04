# Pages: the gaps (Ycode, design, and small businesses)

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
- **Pages (0.21):** done.
  - The whole Google catalogue (1,892 families) from Fontsource, in a searchable picker that shows each font in a sample. A chosen font is downloaded once into the install and published with the site, never loaded from Google.
  - Uploaded fonts: WOFF2 and WOFF, with TTF and OTF converted to WOFF2.
  - Icons: the whole Lucide set (2,502) and Font Awesome Free's 609 brand icons, as plain SVG, with a searchable picker.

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

## The design strand: Ycode's look, the Pages way

Ycode ships 50 section layouts (`public/ycode/layouts/previews`). Together they give its sites a calm, elegant, modern look, and almost none of it depends on Ycode's element-level controls.

### What makes them look elegant

- **Typography does the work:**
  - Large, bold headings with tight letter spacing, over small, muted body text.
  - Often a short label above the heading ("Features", "Pricing").
- **Restraint:**
  - Monochrome.
  - One dark button beside a quiet grey one.
  - Lots of white space.
- **Soft surfaces:**
  - Cards in a pale grey fill rather than outlined.
  - Generously rounded images and cards.
  - Icons in small rounded "chips".
- **Big, confident images:**
  - Wide rounded images.
  - Dark gradient versions of heroes and feature rows.
- **Simple grids:**
  - Two-by-two "bento" grids.
  - Three- and four-column rows.
  - Staggered testimonial cards.

Each is a section layout or a brand setting. So Pages can have the look while keeping its rules: sections follow the brand and can't be broken.

### 1. Brand settings

These are added to Settings → Brand and used by every section:

| Setting | Choices |
|---|---|
| Heading weight and letter spacing | Regular, Bold, Heavy; normal or tight |
| Label above headings | Off, or a short label style (small, muted or accent) for sections that have one |
| Card style | Filled (soft tint), outlined, plain |
| Image corners | Square, soft, rounded (follows the brand radius by default) |
| Icon style | Plain, or in a chip (rounded square, tinted) |

### 2. A "Studio" brand preset

A preset alongside the current ones:

- **Type:** Inter for headings and text, tight bold headings.
- **Colour:** neutral greys, a near-black primary button and a light grey secondary.
- **Surfaces:** filled cards, rounded images and icons in chips.
- **Dark mode:** works as with every preset.

Choose it and every section takes on this look at once. The same sections in a warm, serif or colourful brand stay just as considered. That's the advantage over copying Ycode's look element by element.

### 3. New section types

| Type | Layouts (from Ycode's set) |
|---|---|
| **Stats** | Row of tinted cards; numbers in columns with dividers; bento grid with an image |
| **Team** | List beside an intro; centred grid of round photos |
| **Testimonials** | A single centred quote; a row of three; a wall of cards; cards with logo tiles; a photo beside a quote |
| **Logos** | A strip of client or partner logos (greyscale, coloured on hover) |

### 4. New layouts for existing types

- **Hero:**
  - Split with an image.
  - Heading and buttons over a full-width image.
  - A dark gradient.
  - Centred with an email signup (feeding Campaign).
  - Heading with the image below.
- **Features:** about 12 layouts in Ycode's style:
  - Icon-chip rows.
  - Image beside a two-by-two grid.
  - Cards with "View details".
  - A dark gradient row.
  - A list with ticks.
  - Alternating image and text.
- **Page header:** a label and headline, with buttons beside or below.
- **Blog:**
  - Post headers: an image below, an image beside, and a dark banner, each with the category, author, date and reading time.
  - Post lists: a two-by-two grid with an image on the left, cards with authors, text only, a side list and a featured layout.
- **Navigation and footer:** compact layouts with the logo, links, one button, and social icons.
- **Pricing:** three plans with a monthly/yearly switch and a highlighted plan.
- **FAQ:** a narrow, centred accordion.

### 5. Fonts and icons

- **Fonts:** the whole Google catalogue from Fontsource, served from the site itself, plus uploads (gap 5).
- **Icons:** the full Lucide set and Font Awesome Free's brand icons, with a searchable picker. Typography and icons carry most of this look.

### 6. A little motion

Each section can have an entrance effect: none, fade, rise or slide. Effects are staggered for cards in a grid and switched off for visitors who ask for reduced motion. That's most of the value of Ycode's interaction timelines.

### 7. Starters that show it

At least two starters built on the Studio preset, a service business and a consultant, so a new site starts elegant instead of having to become it.

### Notes

- **Licence:** Ycode is MIT, so its layouts can serve as a reference. Pages writes its own versions (its own HTML, CSS and field structure) with its own placeholder images, so they fit Pages' sections, brand variables and accessibility checks.
- **Checking:** each new layout is checked in light and dark, on phone and desktop, by the pixel diff and the quality and accessibility checks, as the core sections are now.
- **Effort:** about 2 iterations:
  - one for the brand settings, the preset and the four new section types;
  - one for the extra layouts, the motion and the starters.

  Fonts and icons come first or alongside.

## For small businesses

These come from who Pages is for (small businesses, tradies, consultants and side hustles), not from Ycode or Wix.

### Most valuable

#### 1. One business profile, used everywhere

- **What's in it:**
  - Name, legal name and ABN (or the local equivalent).
  - Address, phone and email.
  - Opening hours, including public holidays.
  - Service areas.
  - Social links.
- **Where it lives:** entered once, in Settings → Business.
- **Where it's used:**
  - The footer, contact section, map section and structured data.
  - Contact form emails.
  - Elements in any section, such as `{{> business.phone}}`.
- **Across StudioApps:** the profile is kept by StudioHub and shared with Ledger, BookingStudio and Campaign, so it's typed once for the whole suite. Standalone, Pages keeps its own copy.
- **Effort:** 0.5 in Pages, plus the StudioHub endpoint.

#### 2. Local SEO

- **Structured data:** a `LocalBusiness` block (or the right subtype: Plumber, Electrician, ProfessionalService…) written from the business profile: hours, address, area served, phone, logo and social links.
- **Checklist in Page settings:**
  - Title and description length.
  - An image for sharing.
  - Alt text on every image.
  - One main heading.
  - Words in the address.
  - Links to other pages.
- **On publish:** the quality check reports the same things site-wide.
- **Effort:** 0.5–1. For local trades and services this probably matters more than any design feature.

#### 3. Editing from a phone

- **Why:** owners update their site from a ute or a kitchen.
- **What's needed:** the editor works well on a phone for the everyday jobs:
  - change text;
  - swap a photo (straight from the camera);
  - write and publish a post;
  - read and reply to messages;
  - turn on the announcement bar.

  Designing pages stays a desktop job.
- **Effort:** 1, mostly layout and touch work on the existing screens.

#### 4. Shareable preview links

- **What:** a link to the draft site (or a single page) that works without signing in and expires (a day, a week, or when revoked), for a client, partner or proofreader to look over before publishing.
- **Feedback:** optionally, the person viewing can leave comments, which arrive in Messages.
- **Effort:** 0.5.

### Useful additions

- **Announcement bar and holiday hours:** a bar across the top ("Closed 24 Dec – 3 Jan", "Now taking bookings for March"), with start and end dates so it appears and disappears by itself. Holiday hours in the business profile show on the contact section and in the structured data.
- **Coming-soon and maintenance modes:** a branded holding page (logo, a line of text, a signup for Campaign) while the site is being built, with the real site visible to signed-in people.
- **Ready-made legal pages:** privacy policy and terms drafts based on what the site actually uses (contact form, analytics, Campaign signups, connections, embeds) and the business profile's country. They're a starting point, clearly marked as not legal advice.
- **Share images and icons from the brand:**
  - Social preview images made from the page title, the brand's colours and fonts, and the logo, for any page without its own.
  - Favicons and app icons made from the logo.
- **Privacy-friendly embeds:**
  - YouTube, Vimeo and map embeds show a still and load only when a visitor clicks, with `youtube-nocookie.com`.
  - With no tracking until then, most sites need no cookie banner.
- **Site health:**
  - A weekly check for broken links (inside and out), oversized images, missing alt text, and an expiring domain or certificate.
  - The result goes to the owner by email (through Campaign when it's connected).
- **Visitor numbers in Pages:** a small dashboard from GoatCounter, Plausible or Umami (whichever the site uses), showing visits, top pages, where visitors came from and form messages, so the owner doesn't need another login to see whether the site is working.

## Deliberate differences: leave these alone

- **Element-level design controls** (flex, grid, sizing and spacing per breakpoint, CSS inheritance tooltips). They're Webflow's power and the reason Webflow sites need designers. Pages' sections are responsive by design, so the owner can't break a layout. At most, add per section: hide on phone or desktop, a few spacing steps, and a background choice from the brand.
- **Interaction timelines** (GSAP tweens on click, hover, scroll and load). The entrance effects in the design strand give most of the value.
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
| Polish 1 (0.21, done) | Google fonts and uploads, Lucide and Font Awesome brand icons; layers in the section builder | 5 |
| Polish 2 (0.22, done) | Brand style settings; the Studio Ink, Mono and Stone brands, chosen from cards; Stats, Team, Testimonials and Logos | Design strand |
| Polish 3 (0.23, done) | New layouts for cards, features, hero, page header, questions, footer, plans, post headers and posts; entrance effects; the Service business and Consultant starters on the Studio brands | Design strand |
| 1.1 | Several websites, like Ledger's companies; the business profile and local SEO | (design.md §11), small business 1–2 |
| 1.2–1.3 | Editing on the canvas, and on a phone; shareable preview links | 1, small business 3–4 |
| 1.4 | Collections: references, filters, sorting, next and previous | 3 |
| 1.5 | Shared sections; custom code and the Embed section | 4, 6 |
| 1.6 | API keys and an MCP server; better webhooks | 7, 9 |
| 1.7 | Media folders, cropping, stock photos; backups in the app | 8, smaller |
| 1.8 | Announcement bar, coming soon, share images and icons, privacy-friendly embeds | Small business, useful additions |
| Later | The AI agent; more languages; imports; legal pages; site health; visitor numbers | 7, 2, 10, small business |

Each piece reuses open-source projects (Fontsource, Lucide, Font Awesome Free, SortableJS, Cropper.js, Leaflet), pinned and listed in the third-party notices as core-libraries are now.
