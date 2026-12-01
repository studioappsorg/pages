# Writing a section pack

A **section pack** adds section types, or more layouts for existing ones, to Pages. It's a zip
uploaded in **Library → Packs**, reviewed, and installed for every site on the install (each site can turn
it off). This is the format as of 0.14.

The quickest way to start: open **Library**, pick a section type, and choose **Export this layout** (or
**Export as a pack**). You get a working pack to change and upload again; it appears beside the original.

## The zip

```
pack.json
team/                          a new section type
  type.json
  section.html
  section.css
  variations/
    grid/variation.json
    reveal/variation.json
    reveal/section.html        optional: its own layout
    reveal/section.css         optional: its own styles
    reveal/section.js          optional: its own script (needs approval)
hero-extras/                   more layouts for an existing type
  type.json                    {"extends": "core/hero"}
  variations/
    split-photo/variation.json
    split-photo/section.css
```

Only `.json`, `.html`, `.css`, `.js`, `.md` and `.txt` files are read.

### pack.json

```json
{
  "format": "studiopack/1",
  "id": "com.example.packs.team",
  "name": "Team pack",
  "version": "1.0.0",
  "author": { "name": "Acme", "url": "https://acme.example" },
  "license": "MIT",
  "description": "People, and a hero with a split photo."
}
```

The id is reverse-domain, like a template's. Uploading the same id with a newer version is shown as an
update and replaces the installed one.

### A new section type: type.json

```json
{
  "id": "acme/team",
  "version": "1.0.0",
  "name": "Team",
  "category": "Content",
  "icon": "users",
  "fields": [
    { "key": "heading", "type": "text", "label": "Heading", "default": "Our team" },
    { "key": "people", "type": "list", "label": "People", "fields": [
      { "key": "photo", "type": "image", "label": "Photo" },
      { "key": "name", "type": "text", "label": "Name" },
      { "key": "role", "type": "text", "label": "Role" }
    ] }
  ],
  "variations": ["grid", "reveal"]
}
```

- The id has your own prefix (`acme/…`); `core/` and `studio/` are the app's.
- `fields` is the content every layout shares, so switching layouts keeps what's been typed. Field types:
  text, markdown, richtext, image, gallery, link, select, toggle, number, date, color, list, tags, icon, file,
  video.
- `variations` lists the layouts in order; the first is the one a new section starts with.
- `category` places it in the palette: Headers, Content, Layout, Actions, Collections or Footers.

### More layouts for an existing type

A folder whose `type.json` is just `{"extends": "core/hero"}`, with a `variations/` folder. Each layout
uses the type's fields (and HTML, unless it has its own). A layout whose id the type already has is left
out, so give yours distinct ids.

### A layout: variations/&lt;id&gt;/

`variation.json`:

```json
{
  "name": "Click to reveal",
  "fields": [ { "key": "shade", "type": "select", "options": ["soft", "strong"], "default": "soft" } ],
  "shows": ["heading", "people"],
  "requires": ["alpine"]
}
```

- `fields`: settings of its own, after the type's (keys mustn't clash with the type's).
- `shows`: which of the type's fields it uses (all, if left out).
- `requires`: known libraries it needs: `jquery`, `alpine`, `swiper`, `glightbox`, `motion`.

### Field types and hooks (0.20)

`pack.json` can also name ready-made fields for the pack's own section types (`fieldTypes`), and offer hooks to fill in (`hooks`). Both are described in [search-people-hooks.md](search-people-hooks.md#what-packs-can-add-besides-sections). A pack can be only hooks, with no sections.

## HTML

Placeholders, as in the built-in sections:

```html
<section class="team">
  <div class="ps-container">
    <h2>{{heading}}</h2>
    <ul class="team__grid" role="list">
      {{#each people}}<li><img src="{{photo}}" alt="{{name}}"><h3>{{name}}</h3><p>{{role}}</p></li>{{/each}}
    </ul>
    {{> buttons buttons}}
  </div>
</section>
```

- `{{field}}`, `{{#if field}} … {{else}} … {{/if}}`, `{{#each list}} … {{/each}}`, `{{@index}}`.
- Elements: `{{> buttons field}}`, `{{> logo}}`, `{{> menu}}`, `{{> mode}}`, `{{> icon field}}`,
  `{{> icon 'check'}}`.
- Everything is escaped; there's no way to write raw HTML. Scripts, `on…` attributes, frames and unsafe
  addresses are removed when the pack is installed.
- Library images get their smaller copies, size and description automatically.

## CSS and the brand rule

Write CSS for the section, with `&` for the section itself; it can only style its own sections:

```css
& .team { padding-block: var(--ps-space-l); }
& .team__grid { display: grid; gap: var(--ps-space-m); grid-template-columns: repeat(auto-fill, minmax(14rem, 1fr)); }
& .team__grid img { border-radius: var(--ps-radius); }
& h3 { font-size: var(--ps-step-1); color: var(--ps-text); }
@media (max-width: 40rem) { & .team__grid { gap: var(--ps-space-s); } }
```

A layout's own CSS only reaches sections in that layout.

**The brand rule:** colours, fonts and font sizes come from the brand, so a pack looks right on any site,
in light and dark mode. A layout that breaks it is left out, with the lines listed.

| Use | Not |
|---|---|
| `var(--ps-bg)`, `--ps-text`, `--ps-muted`, `--ps-accent`, `--ps-accent-2`, `--ps-accent-text`, `--ps-on-accent`, `--ps-surface`, `--ps-border`, `--ps-ink`, `--ps-paper` | `#ff0066`, `rgb(…)`, `hsl(…)`, `white`, `navy` |
| `color-mix(in oklab, var(--ps-accent) 20%, transparent)` | |
| `var(--ps-font-heading)`, `var(--ps-font-body)` | `font-family: Georgia` |
| `var(--ps-step--1)` … `var(--ps-step-4)`, `em`, `rem` | `font-size: 14px` |
| `var(--ps-space-xs)` … `var(--ps-space-xl)`, `var(--ps-radius)`, `var(--ps-button-radius)` | |

Allowed exceptions: black shadows (`box-shadow: 0 1px 2px rgb(0 0 0 / .1)`) and monospace fonts for code.

Also refused: `@import`, `url()` to other sites, `expression()`, `javascript:`, and CSS that tries to reach
outside its section.

## Scripts

A layout can run JavaScript in two ways:

- **`section.js`**: the body of a function given `el` (the section) and `ps` (`ps.reducedMotion`,
  `ps.dark()`), run once for each section in that layout, after its libraries load.

  ```js
  // Opening a question closes the others.
  el.querySelectorAll('details').forEach(function (d) { d.setAttribute('name', 'faq-' + el.id); });
  ```

- **Alpine.js attributes** in the HTML (`x-data`, `x-show`, `@click`, `:class`), with
  `"requires": ["alpine"]`.

When the pack is uploaded, the review lists every layout that runs JavaScript, with its script. They're
installed only if the owner approves them; otherwise the scripts, the Alpine attributes and the libraries are
left out and the layout still shows its content. Make sure it does: a slider should be a row you can
scroll, tabs should show every panel, without JavaScript.

Scripts are served as files from the site (`_ps/…`), never inline, and libraries are the app's own pinned
copies, never a CDN.

## Versions

- A newer version of an installed pack is reviewed against the installed one and replaces it when
  installed. Sections keep their content; a layout the new version no longer has falls back to the type's
  first layout.
- Removing a pack does the same; sections of its own types stop showing until it's installed again
  (their content is kept). The Packs list says how many sections in each site use it.

## Your sections

What the section builder saves ([section-builder.md](section-builder.md)) is kept as a pack too,
`local.your-sections`, which the app writes itself. It's listed with the other packs and can be turned off
for a site, but it isn't uploaded: the id is reserved. To share what you've built, export the type or
layout from the Library. A new type you built keeps its id (`own/…`) in the export.

