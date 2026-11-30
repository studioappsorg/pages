"""Sites and pages (read-only in 0.1), and the page preview."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse

from .. import sites
from ..config import Settings
from ..render.components import Library
from ..render.page import render_page
from .deps import library, settings

router = APIRouter(tags=["sites"])
Cfg = Annotated[Settings, Depends(settings)]
Lib = Annotated[Library, Depends(library)]

# Published pages carry no scripts in 0.1, so the preview forbids them outright.
PAGE_CSP = (
    "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' https: data:; font-src 'self' https:; "
    "media-src 'self' https:; frame-ancestors 'self'; base-uri 'none'; form-action 'self' https:"
)


@router.get("/sites")
def list_sites(cfg: Cfg) -> list[dict[str, Any]]:
    return sites.list_sites(cfg)


@router.get("/sites/{site_id}")
def get_site(site_id: str, cfg: Cfg) -> dict[str, Any]:
    site = sites.get_site(cfg, site_id)
    data = sites.load_site(cfg, site_id)
    return site | {"theme": data.theme, "globals": data.globals, "preview_base": f"/site/{site_id}"}


@router.get("/sites/{site_id}/pages")
def list_pages(site_id: str, cfg: Cfg) -> list[dict[str, Any]]:
    sites.get_site(cfg, site_id)
    return sites.page_summaries(cfg, site_id)


@router.get("/sites/{site_id}/pages/{page_id}")
def get_page(site_id: str, page_id: str, cfg: Cfg) -> dict[str, Any]:
    data = sites.load_site(cfg, site_id)
    page = sites.page_by_id(data, page_id)
    sections = sites.load_sections(cfg, site_id, page.id)
    return {
        "id": page.id,
        "slug": page.slug,
        "title": page.title,
        "seo": page.seo,
        "sections": [
            {"id": s.id, "component": s.component_id, "variant": s.variant, "values": s.values}
            for s in sections
        ],
    }


@router.get("/sites/{site_id}/preview/{page_id}", response_class=HTMLResponse)
def preview(site_id: str, page_id: str, cfg: Cfg, lib: Lib) -> HTMLResponse:
    data = sites.load_site(cfg, site_id)
    page = sites.page_by_id(data, page_id)
    html = render_page(data, page, sites.load_sections(cfg, site_id, page.id), lib, base=f"/site/{site_id}")
    return HTMLResponse(html, headers={"Content-Security-Policy": PAGE_CSP, "Cache-Control": "no-store"})
