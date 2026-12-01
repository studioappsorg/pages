# StudioApps Pages

Simple, elegant websites built from templates and sections. Part of [Studio Apps](https://getstudioapps.com):
everything you need and nothing you don't.

- **Templates** are zips (a `template.json`, a screenshot and assets) you install, share and build on.
- **Pages** are made of **sections**, each one a **component** from the library (hero, text, cards, …).
- **Themes** are a handful of design tokens, so any component looks right in any template, light or dark.
- **SQLite** storage, **static publishing**, and forms from Forms.

The full design is in [docs/design.md](docs/design.md).

> **Status: 0.20.0** — sign-in, per-site roles (owners, managers, editors, authors), site search, hooks
> ([docs/search-people-hooks.md](docs/search-people-hooks.md)), the section editor with layouts for each section type, elements and icons,
> sliders, tabs and lightboxes from known libraries, the section builder
> ([docs/section-builder.md](docs/section-builder.md)), blogs with paged post lists and category pages
> ([docs/blog.md](docs/blog.md)), a writing editor for posts with drafts and history
> ([docs/drafts-and-history.md](docs/drafts-and-history.md)), redirects and a contact form with Messages
> ([docs/redirects-and-forms.md](docs/redirects-and-forms.md)), the Library with section packs
> ([docs/section-packs.md](docs/section-packs.md)), connections to APIs with keys kept on the server
> ([docs/connections.md](docs/connections.md)), the visual editor
> (GrapesJS core, page by page), media, the brand (logo, colours with dark mode made for you, a light/dark switch for visitors), site settings, templates (which carry collections, site values and visually designed pages), collections with RSS, static publishing with a Lighthouse and accessibility
> check in CI, Forms forms and Campaign signups, the installer, Docker image, sites on their own
> domains, backups and StudioHub support. The *Product site* starter has every page a product needs.
> 1.0 adds a third starter and the docs. See the iterations table in the design doc.

## Install on a server

On a fresh Ubuntu or Debian server, with an address such as `publish.yourbusiness.com` pointing at it:

```sh
curl -fsSL https://getstudioapps.com/pages | sudo bash
```

It runs behind the server's shared Caddy, alongside any other Studio apps. Give each site its own
domain in **Settings → Site → Domain**. Details, the `pages` command and StudioHub:
[docs/install.md](docs/install.md).

## Run it (VS Code, one press of play)

You need **Python 3.12+** and **Node 22+**.

1. Open the folder in VS Code.
2. **Run and Debug → Run Pages** (or press F5).

The first run creates `.venv` and installs everything (a minute or so); after that it starts in seconds.
The server runs in the Debug Console and your browser opens at <http://localhost:8040>.

The first visit asks you to create the owner's login. A sample site, **Lumen**, is created from the
*Product site* starter on first run, ready to edit. **Open ↗** shows a page full-size at
`/site/<site id>/`, exactly as visitors will see it.

Data lives in `.data/` (delete it to start fresh).

## Run it from a terminal

```sh
node scripts/dev-setup.mjs          # .venv + node_modules
(cd web && npm run build)
.venv/bin/pages serve       # Windows: .venv\Scripts\pages serve
```

## Checks

```sh
cd server && ../.venv/bin/pytest -q && ../.venv/bin/ruff check . && ../.venv/bin/mypy pages
cd web && npm run typecheck
```

Or **Terminal → Run Task → check: everything (as on GitHub)**.

## Layout

```
server/studioapps/pages/   FastAPI app: API, renderer (render/), migrations, dev site server
server/Dockerfile       the image (ghcr.io/studioappsorg/pages)
install/install.sh      the one-line installer
core-sections/          the built-in section types, a folder each with its variations
core-libraries/         the known script libraries sections may use (pinned, with licences)
starter-templates/      starter templates (template.json + assets)
web/                    Preact web app
docs/design.md          the design
```

## Licence

MIT © Gavin Melhuish
