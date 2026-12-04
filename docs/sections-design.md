# Brand → Sections → Pages

*Design for Pages 0.11 to 0.16. Builds on 0.10. December 2026.*

## The idea

A site is designed top-down, in three levels. Each level only uses what the level above gives it.

```
Brand        logo, colours (light and dark), fonts, shape          Settings → Brand
  │
Sections     named types (Hero, Call to action, Menu…)              Library
  │            each with variations: different layouts, same content
  │            variations use brand values only, never fixed colours or fonts
  │
Pages        a stack of sections: pick a type, pick a variation, fill in the content
```

Power comes from the library: as many section types and variations as you like, uploaded, shared or
built visually. Simplicity comes from the rules: change the brand and every section follows, switch
a variation and the content stays, and no section can step outside the brand.

## Where 0.10 already is

| Piece | 0.10 | Gap |
|---|---|---|
| Brand | Theme: light and dark colours, two fonts, radius, width, spacing | Logo is a field on the menu section. Dark colours are entered by hand. No brand screen |
| Section types | 22 components (Hero, Call to action, Menu…) with fields | Type and layout are one thing |
| Variations | `variants`: CSS classes on one shared HTML layout | Can't have a different layout. Can't be added or uploaded |
| Library | Components arrive with templates | No per-type library, no upload of one section |
| Builder | GrapesJS on whole pages (0.10) | Can't make a section and keep it |

## 1. Brand (Settings → Brand)

One screen, with a live preview of a few sample sections beside it.

- **Logo:** a main logo, an optional version for dark backgrounds, and a square mark (favicon, small menus).
  Uploaded once, used everywhere through `{{brand.logo}}`. Sections no longer have their own logo field.
- **Colours:** you choose **four**: background, text, accent and (optionally) a second accent. The rest is
  worked out: muted text, surface, border, text on accent, accent as text. Each is checked for readable
  contrast (WCAG AA), and the screen shows a warning and a suggested fix when one fails.
- **Dark mode, made for you:** when you set the colours, the dark set is generated at the same time.
  Lightness is flipped and the hue is kept (in OKLCH, so the accent stays recognisably the same colour),
  then contrast is checked again. You can open *Dark colours* and adjust any of them. The dark set is never
  something you have to make yourself.
- **Visitors' choice:** a published site follows the visitor's system setting, and a light/dark switch in
  the menu (on by default, as in the other Studio Apps' toolbars) lets them choose. Their choice is
  remembered. The switch can be turned off in Brand.
- **Fonts, shape and spacing:** heading and body fonts, corner radius, page width, spacing (compact,
  comfortable, airy), and button style (rounded, pill, square). These stay as in 0.10.
- **Presets:** a handful of ready-made brands to start from, and a template's brand can be adopted on its own.

Everything becomes the same CSS variables as today (`--ps-bg`, `--ps-accent`…), plus `--ps-accent-2` and
the logo addresses. Nothing in a section needs to know which colours or which mode it's in.

**The brand's style (0.22).** Settings for how every section draws its parts, each a variable a
section uses with today's look as the fallback:

| Variable | Set by | Use it for |
|---|---|---|
| `--ps-heading-weight`, `--ps-heading-tracking` | Heading weight and spacing | Big numbers or quotes set like headings (`h1`–`h4` already follow them) |
| `--ps-label` | Labels above headings | `.ps-eyebrow` already follows it; hidden labels hide `.ps-eyebrow` |
| `--ps-card-bg`, `--ps-card-border` | Cards | Any card or tile: `background: var(--ps-card-bg, var(--ps-surface)); border: 1px solid var(--ps-card-border, var(--ps-border))` |
| `--ps-image-radius` | Picture corners | Photos and pictures (not avatars, which stay round) |
| `--ps-icon-bg`, `--ps-icon-fg`, `--ps-icon-radius`, `--ps-icon-ring` | Icons | An icon's box; or put the icon in `.ps-icon-box`, which uses all four |

**Feature sections.** A section's outermost band, or a panel in it, can carry the class
`ps-feature` (the hero and the call to action do). When the brand's hero and call to action are
set to dark, that element takes the brand's dark colours (every `--ps-` colour, contrast-checked)
over a glow of its second accent, in light and dark mode. Nothing inside needs to change.

## 2. Section types and variations

### A section type

A **type** is a name plus a **content contract**: the fields every one of its variations shows.
For example, *Hero*: small line, heading, text, image, buttons, note.

- Because all of a type's variations share the same fields, **switching variation keeps the content**. A
  hero with a centred layout becomes an image-left hero and nothing has to be typed again.
- A variation may leave a field out (a centred hero without an image just ignores it) or add an
  **optional extra field** of its own (a hero with a background video). Extras are kept if you switch away
  and back.
- Types are named and grouped as now: Headers (Menu, Hero, Page header), Content (Text, Image and text,
  Feature list, Quote, Questions), Actions (Call to action, Buttons, Plans, Signup, Form), Lists
  (Collection list, Downloads), Footers.
- New types can be added (for example *Team*, *Testimonials*, *Logos*, *Timeline*), each with its contract.

### A variation

A **variation** is one layout for a type: HTML with placeholders, plus CSS. It has a name, and the HTML uses
the same simple placeholders as today (`{{heading}}`, `{{#each buttons}}`). A variation without its own HTML
or CSS uses the type's, so a variation can be as small as a few CSS rules.

*As built (0.12):* pictures of layouts are drawn by the server with the section's content and the site's
brand, so no thumbnail files are needed (a `thumbnail.webp` may come with packs later). A variation's CSS is
written for the section (`& .hero__inner { … }`) and is nested in `&.ps-v-<id> { … }` when loaded. The first
variation listed is the default and is stored as no variant, so sections from before 0.12 keep their layout.

### Elements inside a section

Sections can include **elements**: small parts that are the same everywhere, so a variation doesn't
re-invent them.

| Element | Used as | Gives |
|---|---|---|
| Button, button row | `{{> buttons buttons}}` | Primary/secondary buttons in the brand's button style |
| Image | `{{> image image}}` | Responsive image with alt text and sizes |
| Logo | `{{> logo}}` | The brand logo, switching for dark mode |
| Menu links | `{{> menu}}` | The site menu, current page marked |
| Form, signup | `{{> form form}}`, `{{> signup list}}` | Forms and Campaign, as in 0.7 |
| Collection list | `{{> list collection}}` | Items from a collection, as in 0.5 |
| Icon | `{{> icon name}}` | A small built-in icon set, coloured by the brand |

Elements are rendered by the server, so they always follow the brand and the safety rules. A section's
HTML only lays them out. This is how a section "includes other elements" without any scripts.

*As built (0.13):* the elements are `buttons`, `logo`, `menu`, `mode` (the light/dark switch) and `icon`
(`{{> icon field}}` or `{{> icon 'check'}}`). Images didn't need an element: every library image already
gets its smaller copies, size and description from the renderer. Forms, signups and collection lists stay
sections for now.

### On disk: a folder per type

```
sections/
  hero/
    type.json                 id, version, name, group, icon, the content contract (fields), variations in order
    section.html              shared by the variations that have no layout of their own
    section.css               shared styles
    variations/
      image-right/
        variation.json        name, extra fields, which of the type's fields it shows
        section.html          optional: its own layout (otherwise the type's)
        section.css           optional: its own styles
      centered/
        …
      video-background/
        …
  call-to-action/
    type.json
    variations/
      banner/
      split/
```

A **section pack** is a zip with the same layout. It can hold new variations for existing types, new types,
or both. Templates carry the sections they use in the same way.

## 3. The library

**Library** in the main menu (beside Pages, Collections, Media, Templates): one row per section type,
showing its variations as thumbnails in the site's own brand.

- **Sources:** built in, uploaded (packs), made here (the builder), and from templates. Each variation
  shows where it came from.
- **Upload:** a pack is checked before anything is installed, as templates are today: the HTML is cleaned,
  and the CSS is scoped to the section and **checked against the brand rule**. No fixed colours, fonts or
  font sizes, only brand variables (`var(--ps-accent)`, `var(--ps-step-2)`…). A variation that breaks the
  rule is shown with the lines at fault and isn't installed. Upgrades keep pages on the version they use
  until you choose *Update*.
- **Per site or shared:** variations are installed for the whole install and switched on per site, so a
  favourite CTA can be used on every site.
- **On a page:** *Add section* asks for the type, then shows that type's variations as thumbnails. In a
  section's settings, *Variation* shows the same thumbnails, and switching keeps the content.

*As built (0.14):* the pack format and the rules are in [section-packs.md](section-packs.md). Packs are on
for every site unless a site turns one off. An update replaces the installed version once reviewed (rather
than keeping old versions side by side). Templates can't carry packs' layouts yet, and can't bring
scripts; that's still to do.

## 4. The visual section builder

GrapesJS (from 0.10) moves to where it's most useful: building **one section** at a time.

- **Start from:** an existing variation (*Duplicate and edit*) or a blank section of a chosen type.
- **The canvas** shows the section in the site's brand, at desktop, tablet and phone widths, in light and
  dark mode side by side.
- **Styling uses brand values only**, as in 0.10's style panel: colour, font, size, spacing and radius are
  chosen from the brand, so whatever is built follows the brand later too.
- **Content:** each text, image or button is **linked to a field** of the type's contract (click the
  heading, choose *Heading*). What isn't linked is fixed text. Elements (buttons, image, logo, form) are
  dragged in from a side panel.
- **Save to library** stores it as a variation (cleaned HTML and CSS, a thumbnail made from the canvas),
  ready to use on any page and to export as a pack.

**Whole-page visual design** (0.10) stays for one-off pages, such as a launch page, but sections are the
main way to build. *To decide: see question 1.*

## 5. Scripts: known libraries

Sections can use JavaScript from a **library of known libraries**, so sites can have sliders, accordions,
lightboxes, tabs and animation without anyone pasting scripts into pages.

- **The libraries** ship with Pages, pinned to a version and served from the site itself (no CDN, so
  nothing breaks or changes underneath a site, and visitors aren't tracked). A starting set:

  | Library | For |
  |---|---|
  | jQuery 4.1.0 | Familiar plugins and simple behaviour |
  | Alpine.js 3.17.5 | Small interactions written in the HTML: tabs, accordions, menus, toggles |
  | Swiper 14.5.0 | Sliders and carousels |
  | GLightbox 3.3.1 | Image and video lightboxes |
  | Motion 14.14.0 | Animation and scroll effects |

  *As built (0.13):* GSAP was replaced by Motion (MIT): GSAP's licence doesn't allow it in tools that let
  people build animations visually without code, which a website builder is.

  More can be added to the list in a later version; each one is reviewed and pinned before it's added.
- **A variation declares what it needs** in `variation.json`, for example `"requires": ["swiper@11"]`.
  A page loads a library only if a section on it needs it, once, at the end of the page.
- **Each variation may include a small `section.js`** that starts its library (for example, creating the
  slider). It runs once for each copy of the section on the page, and is given that section's element
  (`el`) and a few helpers (`ps.reducedMotion`, `ps.dark()`). It's written as the body of that function.
- *As built (0.13):* every script is a file served from the site (`_ps/ps.js`, `_ps/sections/…`,
  `_ps/lib/…`), so pages carry no inline script of their own and the preview allows scripts from the app
  only. A section that needs scripts is marked `data-ps-script="core/slider#one"`.
- **Without JavaScript the content is still there** (slides shown one after another, accordion panels open).
  This is checked for the built-in variations.
- **Safety:** section HTML still can't contain `<script>` or `on…` attributes; scripts come only from the
  library list and from `section.js` files. When a pack with scripts is uploaded, the Library says which
  variations run JavaScript and which libraries they use, and the owner approves them before they're
  installed. Built-in and builder-made variations are trusted.
- **The preview** in the editor runs the same scripts, so a slider slides while you edit.

Fits into: **0.13** (libraries, `requires`, `section.js`, and built-in Slider, Accordion, Tabs, Gallery
lightbox variations) and **0.14** (the approval step for uploaded packs).

## 6. Calling APIs

Sections can show data from APIs: charts from ephemeralREST, prices, availability from BookingStudio, the
latest releases from GitHub, anything with a JSON API. Three ways, for three kinds of API:

| Way | For | Keys | When it runs |
|---|---|---|---|
| **From the browser** | Public APIs that allow it (CORS) | None | Live, in the visitor's browser |
| **Through the site (connections)** | APIs that need a key, or don't allow browsers | Kept on the server | Live, through the site's own address |
| **At publish** | Data that changes now and then | Kept on the server | When the site is published, and on a schedule |

### Connections (Settings → Connections)

A **connection** is a named API the site may use: a name (`ephemeris`), a base address
(`https://ephemeris.example.com/v1`), and optionally a key and how it's sent (a header, or a query value).

- Keys are stored encrypted on the server and **never reach the browser** or the published files.
- **What may be called is listed:** allowed paths (`/chart`, `/positions/*`) and methods (GET, or POST too).
  Anything else is refused, so a connection can't be used as an open relay.
- **Limits:** responses can be cached (for example 10 minutes), and calls are rate-limited per visitor.
- Studio Apps already connected in 0.7 (Campaign, Forms) appear here too, and BookingStudio,
  Ledger and AstrologyStudio can join the same way.

### From a section

A variation's `section.js` (§5) gets a small helper:

```js
export default async function (el, ps) {
  const chart = await ps.api('ephemeris', '/chart', { date: el.dataset.date, lat: -31.95, lon: 115.86 });
  // …draw it into el
}
```

- `ps.api(name, path, params)` calls the connection **through the site's own address**
  (`/_ps/api/ephemeris/chart?…`). The app checks the path is allowed, adds the key, applies the cache and
  limit, and returns the JSON. Errors come back as a plain message the section can show.
- `ps.fetch(url)` calls a public API directly from the browser. The site's settings list which addresses
  scripts may reach (this becomes the page's `connect-src`).
- A section's fields can feed the call, so a page editor can change the date or location without touching
  code.

### At publish

A section, or a whole collection, can be **filled from a connection when the site is published**: the JSON
is mapped to fields (for example `releases[].tag_name` → *Title*) and written into the static pages, so they
load fast, need no live call and are seen by search engines. A schedule (hourly, daily) republishes when the
data changes.

### Where the live calls run

Live calls go through the app, which already serves each site on its own domain (0.8). A site exported as
plain files and hosted elsewhere keeps its browser calls and its at-publish data, but not live connection
calls.

### As built (0.16)

- Guide: [section-builder.md](section-builder.md). Opened from the Library (*New layout*, *Duplicate and
  edit*, *New section type*) and from the layout picker.
- The builder edits plain HTML with the links as `data-psb-…` attributes; saving turns them into the
  template language (`builder.py`). All 41 built-in layouts make the round trip unchanged.
- Saves go to **Your sections**, a pack the app writes (`own_sections.py`). New types are `own/<name>`;
  layouts for other types are added with `extends`, including types from other packs.
- Thumbnails aren't stored: the Library and the layout picker draw every layout live in the site's brand,
  as they do for the others.
- Not yet: dragging in a form element, and opening a template's own sections (export them as a pack).

### As built (0.15)

- Connections live in Settings → Connections, one list per site; keys are encrypted with a key file in the
  data folder. Guide: [connections.md](connections.md).
- Path patterns: `*` is one part, a trailing `/**` anything below. GET always, POST if ticked.
- The **From an API** section (List, Cards) fills at publish; mappings are `{path}` templates, and
  `{today}` works in the path and query. Republishing every hour or day is a site setting, checked every
  five minutes; it doesn't run in StudioHub mode.
- Not yet: collections filled from a connection (sections only for now), and the Studio Apps
  connections (0.7) don't appear in this list.
- ephemeralREST needs keys, so the worked example uses a stand-in with the same shape
  (`examples/ephemeris-standin/`) and the *Sky today* pack (`examples/packs/sky-today/`).

## Iterations

| Version | Delivers |
|---|---|
| 0.11 ✓ | **Brand:** Settings → Brand with live preview; logo (main, dark, mark) used through `{{brand.logo}}`; four colours in, the rest worked out; dark set generated with OKLCH and contrast-checked, adjustable; second accent; button style; presets; visitors' light/dark switch |
| 0.12 ✓ | **Types and variations:** the folder format; the 22 components become types, with today's variants becoming variations; variation picker with thumbnails; switching keeps content; extra fields |
| 0.13 ✓ | **Elements and scripts:** buttons, image, logo, menu, form, signup, list, icon as `{{> element}}`; the known-libraries list (§5) with `requires` and `section.js`; new variations: Slider, Accordion, Tabs, Gallery with lightbox, and more for Hero, Call to action and Footer |
| 0.14 ✓ | **Library and packs:** Library screen; pack upload with the brand rule check and approval of scripts; versions and *Update*; templates carry sections in the same layout; export a type or variation as a pack |
| 0.15 ✓ | **APIs (§6):** Settings → Connections (address, encrypted key, allowed paths and methods, cache, limits); `/_ps/api/…` on each site; `ps.api` and `ps.fetch` in `section.js`; sections and collections filled from a connection at publish, with a schedule; a worked example with ephemeralREST |
| 0.16 ✓ | **Section builder:** GrapesJS for one section, brand values only, link content to fields, drag in elements, light and dark side by side, save to library with thumbnail |
| 0.17 ✓ | **Blogs** ([blog.md](blog.md)): blog pages, category and tag pages, the Posts section with paging in the browser |
| 0.18 ✓ | **Writing and safety** ([drafts-and-history.md](drafts-and-history.md)): writing editor for posts, posts named as posts, choose what to publish, drafts held back, history with restore |
| 0.19 ✓ | **Ready for real sites** ([redirects-and-forms.md](redirects-and-forms.md)): redirects when addresses change, and a contact form with Messages and email |
| 0.20 ✓ | **Before 1.0** ([search-people-hooks.md](search-people-hooks.md)): the rename to Pages, site search, per-site roles, hooks, and field types and hooks in packs |
| 1.0 | astrologystudio.online live on it; docs (brand, sections, writing a variation, packs) |

Each iteration keeps existing sites working: 0.12 migrates sections to type plus variation without changing
how any published page looks, and the quality check runs on the sample sites throughout.

## Decided (1 December 2026)

1. **Whole-page visual design stays** for now, beside the section builder.
2. **A light/dark switch is on the published site's menu by default**, like the toolbar in the other Studio
   Apps. It follows the visitor's system setting until they choose, then remembers their choice. It can be
   turned off in Brand.
3. **Packs stay as files** you upload until after 1.0. A shared catalogue comes later.
