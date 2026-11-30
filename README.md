# PublishStudio

Simple, elegant websites built from templates and sections. Part of [Studio Apps](https://getstudioapps.com):
everything you need and nothing you don't.

- **Templates** are zips (a `template.json`, a screenshot and assets) you install, share and build on.
- **Pages** are made of **sections**, each one a **component** from the library (hero, text, cards, …).
- **Themes** are a handful of design tokens, so any component looks right in any template, light or dark.
- **SQLite** storage, **static publishing**, and forms from FormStudio.

The full design is in [docs/design.md](docs/design.md).

> **Status: 0.1.0** — the foundations. The renderer, the core components, a sample site and a read-only
> Pages screen with live preview. Editing arrives in 0.2. See the iterations table in the design doc.

## Run it (VS Code, one press of play)

You need **Python 3.12+** and **Node 22+**.

1. Open the folder in VS Code.
2. **Run and Debug → Run PublishStudio** (or press F5).

The first run creates `.venv` and installs everything (a minute or so); after that it starts in seconds.
The server runs in the Debug Console and your browser opens at <http://localhost:8040>.

A sample site, **Lumen**, is created from the *Product site* starter on first run. The Pages screen
previews it; **Open site ↗** shows it full-size at `/site/<site id>/`, exactly as visitors will see it.

Data lives in `.data/` (delete it to start fresh).

## Run it from a terminal

```sh
node scripts/dev-setup.mjs          # .venv + node_modules
(cd web && npm run build)
.venv/bin/publishstudio serve       # Windows: .venv\Scripts\publishstudio serve
```

## Checks

```sh
cd server && ../.venv/bin/pytest -q && ../.venv/bin/ruff check . && ../.venv/bin/mypy publishstudio
cd web && npm run typecheck
```

Or **Terminal → Run Task → check: everything (as on GitHub)**.

## Layout

```
server/publishstudio/   FastAPI app: API, renderer (render/), migrations, dev site server
core-components/        the built-in component library, one JSON file each
starter-templates/      starter templates (template.json + assets)
web/                    Preact web app
docs/design.md          the design
```

## Licence

MIT © Gavin Melhuish
