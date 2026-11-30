# Changelog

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
