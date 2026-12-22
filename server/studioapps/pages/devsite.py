"""The development site server: each site browsable at /site/<site id>/, rendered on every
request, so you can click around a site exactly as visitors will see it once published.

On a real server the edge (Caddy) serves the published static files instead; this exists so one
press of play in VS Code is all you need.
"""

from __future__ import annotations

import re
import tempfile
import zipfile
from pathlib import Path
from typing import Annotated

import anyio
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.background import BackgroundTask

from . import connections, forms, hooks, redirects, sites, templates
from .access import site_access
from .api.deps import library, settings
from .api.sites import page_csp
from .collections import count_download
from .config import Settings
from .db import site_database
from .render.components import Library
from .render.items import rss, visible
from .render.page import render_page, url_resolver
from .render.posts import archive_base, index_json
from .render.scripts import ps_file
from .render.search import entry as search_entry
from .render.search import index_json as search_json

# Sites may hold drafts, so in development they need a signed-in person too.
router = APIRouter(include_in_schema=False, dependencies=[Depends(site_access)])
Cfg = Annotated[Settings, Depends(settings)]
Lib = Annotated[Library, Depends(library)]


@router.get("/site/{site_id}/assets/{path:path}")
def asset(site_id: str, path: str, cfg: Cfg) -> Response:
    """A file from the site's assets/ (what its templates brought)."""
    return _file(cfg, site_id, "assets", path)


@router.get("/site/{site_id}/media/{path:path}")
def media_file(site_id: str, path: str, cfg: Cfg) -> Response:
    """A file from the site's media library."""
    return _file(cfg, site_id, "media", path)


def _file(cfg: Settings, site_id: str, folder: str, path: str) -> Response:
    try:
        root = (sites.assets_dir(cfg, site_id) if folder == "assets" else sites.media_dir(cfg, site_id)).resolve()
    except ValueError as exc:
        raise HTTPException(404) from exc
    candidate = (root / path).resolve()
    if not candidate.is_file() or not candidate.is_relative_to(root):
        raise HTTPException(404)
    headers = {"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"}
    if folder == "media" and path.startswith("files/"):
        headers["Content-Security-Policy"] = "sandbox"  # a PDF can't run scripts with the site's address
    return FileResponse(candidate, headers=headers)


@router.api_route("/site/{site_id}/_ps/api/{name}/{path:path}", methods=["GET", "POST"])
async def api_call(site_id: str, name: str, path: str, request: Request, cfg: Cfg) -> Response:
    """A section calling one of the site's connections, in the preview (published sites: sitehost)."""
    body = await request.body() if request.method == "POST" else None
    client = request.client.host if request.client else ""

    def run() -> tuple[int, bytes, str]:
        with sites.site_db(cfg, site_id) as conn:
            return connections.call(conn, cfg.data_dir, site_id, name, "/" + path, request.url.query,
                                    request.method, body, client, private_ok=not cfg.hub)  # fmt: skip

    try:
        status, data, ctype = await anyio.to_thread.run_sync(run)
    except (sites.NotFound, ValueError) as exc:
        raise HTTPException(404) from exc
    except connections.CallError as exc:
        return JSONResponse({"error": exc.message}, status_code=exc.status, headers={"Cache-Control": "no-store"})
    return Response(data, status_code=status, media_type=ctype, headers={"Cache-Control": "no-store"})


# Forms are sent by visitors, signed in or not, without the editor's security token: this route asks
# for nothing the published site's /_ps/form doesn't (a Contact form section's id and its fields).
public_router = APIRouter(include_in_schema=False)


@public_router.get("/_ps/archive/{token}.zip")
def archive(token: str) -> Response:
    """A published site's files as a zip, for a `published` hook's receiver (hooks.py): the link in
    the hook's message works for an hour, without signing in."""
    folder = hooks.archive_folder(token)
    if folder is None or not folder.is_dir():
        raise HTTPException(404, "This link has run out. Publish again for a new one.")
    spool = tempfile.NamedTemporaryFile(suffix=".zip", delete=False)  # noqa: SIM115 - removed after sending
    with spool, zipfile.ZipFile(spool, "w", zipfile.ZIP_DEFLATED) as zf:
        for file in sorted(folder.rglob("*")):
            if file.is_file() and not file.name.startswith(".pages-"):
                zf.write(file, file.relative_to(folder).as_posix())
    return FileResponse(spool.name, media_type="application/zip", filename="site.zip",
                        background=BackgroundTask(Path(spool.name).unlink, missing_ok=True))  # fmt: skip


@public_router.post("/site/{site_id}/_ps/form")
async def form_post(site_id: str, request: Request, cfg: Cfg) -> Response:
    """A Contact form sent from the preview (opened on its own: the editor's preview frame doesn't
    send forms). Kept and emailed like the published site's."""
    try:
        database = site_database(cfg, site_id)
    except ValueError as exc:
        raise HTTPException(404) from exc
    raw = await request.form()
    form = {k: v for k, v in raw.items() if isinstance(v, str)}
    client = request.client.host if request.client else ""
    outcome = await anyio.to_thread.run_sync(lambda: forms.handle(database, cfg.data_dir, site_id, form, client, cfg))
    if outcome is None:
        raise HTTPException(404)
    return RedirectResponse(
        f"{cfg.base_path}/site/{site_id}{outcome.page.rstrip('/')}#{outcome.anchor}", status_code=303
    )


@router.get("/site/{site_id}/_ps/{path:path}")
def ps_asset(site_id: str, path: str, cfg: Cfg, lib: Lib) -> Response:
    """The page runner, a section's script or a known library's file (published sites get copies)."""
    try:
        with sites.site_db(cfg, site_id) as conn:
            site_lib = templates.site_library(conn, lib)
    except (sites.NotFound, ValueError) as exc:
        raise HTTPException(404) from exc
    if path == "search.json":
        return Response(_search_index(cfg, site_id, site_lib), media_type="application/json",
                        headers={"Cache-Control": "no-cache"})  # fmt: skip
    if m := re.fullmatch(r"posts/([A-Za-z0-9_-]{1,80})\.json", path):
        # The posts index, as publishing writes it (lists that page in the browser).
        data = sites.load_site(cfg, site_id)
        collection = data.collection(m.group(1))
        if collection is None:
            raise HTTPException(404)
        body = index_json(collection, data.media, archive_base(data.pages, collection.id, drafts=True))
        return Response(body, media_type="application/json", headers={"Cache-Control": "no-cache"})
    found = ps_file(path, site_lib)
    if found is None:
        raise HTTPException(404)
    return Response(
        found[0], media_type=found[1], headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"}
    )


def _search_index(cfg: Settings, site_id: str, library: Library) -> str:
    """The search index as publishing writes it, from the preview's pages (drafts too)."""
    data = sites.load_site(cfg, site_id)
    base = f"{cfg.base_path}/site/{site_id}"
    found: list[dict[str, str]] = []
    for p in data.pages:
        if p.item_template or p.slug == "/404" or p.seo.get("noindex"):
            continue
        sections = sites.load_sections(cfg, site_id, p.id)
        if hit := search_entry(p.slug, render_page(data, p, sections, library, base=base)):
            found.append(hit)
    for collection in data.collections:
        item_page = next((p for p in data.pages if p.id == collection.item_page), None)
        if item_page is None:
            continue
        sections = sites.load_sections(cfg, site_id, item_page.id)
        for item in visible(collection):
            html = render_page(data, item_page, sections, library, base=base, item=item)
            if hit := search_entry(collection.item_url(item), html):
                found.append(hit)
    return search_json(found)


@router.get("/site/{site_id}/dl/{item_id}")
def download(site_id: str, item_id: str, cfg: Cfg) -> Response:
    """Count a download, then send the visitor to the file."""
    try:
        data = sites.load_site(cfg, site_id)
    except (sites.NotFound, ValueError) as exc:
        raise HTTPException(404) from exc
    for collection in data.collections:
        item = next((i for i in collection.items if i.id == item_id), None)
        file_field = next((f["key"] for f in collection.fields if f["type"] == "file"), None)
        if item is None or file_field is None:
            continue
        path = str(item.values.get(file_field) or "")
        if not path.startswith("media/files/"):
            break
        with sites.site_db(cfg, site_id) as conn:
            count_download(conn, item_id)
        return RedirectResponse(f"{cfg.base_path}/site/{site_id}/{path}", status_code=302)
    raise HTTPException(404)


@router.get("/site/{site_id}")
@router.get("/site/{site_id}/{path:path}")
def page(site_id: str, cfg: Cfg, lib: Lib, request: Request, path: str = "") -> Response:
    try:
        data = sites.load_site(cfg, site_id)
        kind, found, extra = sites.find_address(data, path, include_drafts=True)
    except sites.NotFound as exc:
        # An old address: follow its redirect, as the published site will.
        try:
            with sites.site_db(cfg, site_id) as conn:
                moved = redirects.table(conn, set()).get(redirects.clean_path("/" + path))
        except (redirects.RedirectError, sites.NotFound, ValueError):
            moved = None
        if moved is None:
            raise HTTPException(404, "No such page") from exc
        target = moved if moved.startswith("http") else f"{cfg.base_path}/site/{site_id}{moved}"
        return RedirectResponse(target, status_code=301)
    except ValueError as exc:
        raise HTTPException(404, "No such page") from exc
    base = f"{cfg.base_path}/site/{site_id}"
    if kind == "feed":
        origin = str(request.base_url).rstrip("/")
        name = str(data.globals.get("siteName") or data.name)
        xml = rss(name, str(data.globals.get("description") or ""), found, origin, url_resolver(base), data.media)
        return Response(xml, media_type="application/rss+xml")
    with sites.site_db(cfg, site_id) as conn:
        site_lib = templates.site_library(conn, lib)
    item = extra[1] if kind == "item" else None
    archive = extra if kind == "archive" else None
    html = render_page(
        data, found, sites.load_sections(cfg, site_id, found.id), site_lib, base=base, item=item, archive=archive
    )
    return HTMLResponse(html, headers={"Content-Security-Policy": page_csp(data), "Cache-Control": "no-store"})
