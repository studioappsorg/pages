"""The development site server: each site browsable at /site/<site id>/, rendered on every
request, so you can click around a site exactly as visitors will see it once published.

On a real server the edge (Caddy) serves the published static files instead; this exists so one
press of play in VS Code is all you need.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, Response

from . import sites
from .api.deps import library, settings
from .api.sites import PAGE_CSP
from .auth import current_user
from .config import Settings
from .render.components import Library
from .render.page import render_page

# Sites may hold drafts, so in development they need a signed-in person too.
router = APIRouter(include_in_schema=False, dependencies=[Depends(current_user)])
Cfg = Annotated[Settings, Depends(settings)]
Lib = Annotated[Library, Depends(library)]


@router.get("/site/{site_id}/assets/{path:path}")
def asset(site_id: str, path: str, cfg: Cfg) -> Response:
    try:
        root = sites.assets_dir(cfg, site_id).resolve()
    except ValueError as exc:
        raise HTTPException(404) from exc
    candidate = (root / path).resolve()
    if not candidate.is_file() or not candidate.is_relative_to(root):
        raise HTTPException(404)
    return FileResponse(candidate, headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"})


@router.get("/site/{site_id}")
@router.get("/site/{site_id}/{path:path}")
def page(site_id: str, cfg: Cfg, lib: Lib, path: str = "") -> HTMLResponse:
    try:
        data = sites.load_site(cfg, site_id)
        found = sites.page_by_slug(data, path)
    except (sites.NotFound, ValueError) as exc:
        raise HTTPException(404, "No such page") from exc
    html = render_page(data, found, sites.load_sections(cfg, site_id, found.id), lib, base=f"/site/{site_id}")
    return HTMLResponse(html, headers={"Content-Security-Policy": PAGE_CSP, "Cache-Control": "no-store"})
