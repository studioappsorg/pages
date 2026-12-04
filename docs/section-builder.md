# The section builder

Build a section's layout visually, in your brand, and keep it in your library. You can use it on any page
of any site and share it as a pack.

## Opening it

- **Library → a section type → New layout:** a blank section of that type, with its fields ready to drop
  in.
- **Library → a layout → Duplicate and edit:** a copy of an existing layout to change. The original stays
  as it is.
- **Library → New section type:** a section of your own. Name it, list what it holds (its fields), then
  lay it out.
- **When adding a section,** the layout picker has a *Build a layout* link.

Layouts you've made show **Edit** instead, which changes them in place.

## The screen

| Part | What it does |
|---|---|
| **Blocks** (left) | **Fields:** the type's content, already linked (Heading, Text, a list of People…). **Elements:** buttons, logo, menu, the light/dark switch, an icon. **Parts:** containers, columns, a card, fixed text. Drag them into the section. |
| **Layers** (left) | Everything inside the section, in order (its outer wrapper is fixed). Drag to move or nest, double-click to rename, the eye hides a part while you work. A part tied to a field or a list shows it in ‹ ›: `Text ‹heading›`, `Li ‹list: cards›`, `Span ‹if icon›`. |
| **Canvas** | The section in your brand. **Desktop / Tablet / Phone** set the width; **Light / Dark** set the colours. |
| **As published** (below) | The section as it will appear on a page, light and dark side by side, with sample content. Anything that would stop it saving is listed here. |
| **Content** (right) | What the selected part shows (see below). |
| **Style** (right) | Your brand's own colours, fonts, sizes, spacing and corners, per width. Nothing outside the brand can be chosen, so the layout follows any site's brand. |
| **Fields** (right) | What the type holds. You can change your own types' fields. A built-in type's fields are fixed, but a layout can add settings of its own. |

## Linking content

Select something and choose under **Content**:

- **Shows:** which field's text it shows (Heading, Text…). Otherwise it's fixed text: double-click to edit
  it.
- **Picture from**, **Description from:** for pictures. A picture must come from an image field, because
  the layout can be used on any site.
- **Link to:** for links, a link field.
- **Repeat for each:** repeats the element once for each item of a list field (each person, each card).
  Inside it, the item's own fields are offered.
- **Show only when this has content**, **Hide when this has content:** for optional parts, such as an
  eyebrow line or a photo. Picture blocks get *Show only when* their field has a picture by default.

On the canvas, linked text is underlined, repeated parts are outlined, and parts that show only sometimes
are dashed.

## Saving

**Save to library** checks the layout and puts it in **Your sections**:

- **Its fields:** everything it's linked to must be one of the section's fields.
- **The brand rule:** no fixed colours, fonts or sizes, the same rule as for packs.
- **Safe HTML only:** no scripts, no `on…` attributes, nothing that reaches outside the section.

It's then in the layout picker of every section of that type, on every site. *Your sections* is a pack
the app writes itself (`data/packs/local.your-sections/`): it appears under Library → Packs, can be turned
off for one site, and its types and layouts export like any other.

**Remove** (on your own layouts) takes a layout out. Sections using it go back to the type's first
layout. A type of your own goes when its last layout does.

## What it can and can't open

Every built-in layout opens in the builder. A layout from a pack opens if its template can be shown as
linked HTML. It can't be shown when a condition starts in one element and ends in another, or when a
repeated part is two elements side by side. Those can still be changed by hand: export them as a pack.

Sections that came with a template belong to that template's sites. Export them as a pack to build on
them.

## How it's stored

The builder works on plain HTML with the links recorded as attributes. Saving turns them into the
template language every section uses:

| In the builder | Saved as |
|---|---|
| `<h2 data-psb-text="heading">` | `<h2>{{heading}}</h2>` |
| `<img data-psb-a-src="photo">` | `<img src="{{photo}}">` |
| `<li data-psb-each="people">` | `{{#each people}}<li>…</li>{{/each}}` |
| `data-psb-if="photo"`, `data-psb-unless="video"` | `{{#if photo}}…{{/if}}`, `{{#unless video}}…{{/unless}}` |
| `<ps-element name="buttons" value="buttons">` | `{{> buttons buttons}}` |
| styles on `#i3k9` | the class `b-i3k9`, so a section can be on a page more than once |

Built-in layouts go through the same conversion in the tests and come back unchanged, so duplicating one
starts from exactly what it draws.
