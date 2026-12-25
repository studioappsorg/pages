"""History and drafts (0.18): what's changed since publishing, holding changes back, and the
versions of pages and items (see them, put one back)."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from .. import frame, sites, templates, versions
from ..access import site_access
from ..auth import User, current_user
from ..config import Settings
from ..db import transaction
from ..publish import _live
from ..render.components import Library
from ..render.page import SectionData, render_page
from .deps import library, settings
from .sites import page_csp

router = APIRouter(tags=["history"], dependencies=[Depends(site_access)])
Cfg = Annotated[Settings, Depends(settings)]
Lib = Annotated[Library, Depends(library)]
Kind = Literal["pages", "items"]


def _kind(kind: Kind) -> str:
    return "page" if kind == "pages" else "item"


@router.get("/sites/{site_id}/changes")
def changes(site_id: str, cfg: Cfg) -> list[dict[str, Any]]:
    """Pages and items that will look different on the site after publishing."""
    with sites.site_db(cfg, site_id) as conn:
        return [c.as_dict() for c in versions.changes(conn)]


class Hold(BaseModel):
    hold: bool


@router.put("/sites/{site_id}/{kind}/{target}/hold")
def hold(site_id: str, kind: Kind, target: str, body: Hold, cfg: Cfg) -> dict[str, Any]:
    """Hold a page's or item's changes back from publishing (the site keeps its live version)."""
    with sites.site_db(cfg, site_id) as conn:
        try:
            versions.set_hold(conn, _kind(kind), target, body.hold)
        except versions.NotFound as exc:
            raise HTTPException(404) from exc
    return {"hold": body.hold}


@router.get("/sites/{site_id}/{kind}/{target}/versions")
def list_versions(site_id: str, kind: Kind, target: str, cfg: Cfg) -> list[dict[str, Any]]:
    with sites.site_db(cfg, site_id) as conn:
        try:
            return versions.listing(conn, _kind(kind), target)
        except versions.NotFound as exc:
            raise HTTPException(404) from exc


@router.post("/sites/{site_id}/{kind}/{target}/versions/{version_id}/restore")
def restore(
    site_id: str,
    kind: Kind,
    target: str,
    version_id: str,
    cfg: Cfg,
    lib: Lib,
    user: Annotated[User, Depends(current_user)],
) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        try:
            with transaction(conn):
                versions.restore(conn, _kind(kind), target, version_id, user.name or user.email)
        except versions.NotFound as exc:
            raise HTTPException(404) from exc
        if kind == "pages":  # the header and footer stay the site's, not the older version's
            frame.adopt(conn, [target], frame.placements(templates.site_library(conn, lib)))
    return {"restored": version_id}


@router.get("/sites/{site_id}/{kind}/{target}/versions/{version_id}/preview", response_class=HTMLResponse)
def preview(site_id: str, kind: Kind, target: str, version_id: str, cfg: Cfg, lib: Lib) -> HTMLResponse:
    """A page, or an item's page, as it was in a version."""
    with sites.site_db(cfg, site_id) as conn:
        try:
            content = versions.version(conn, _kind(kind), target, version_id)
        except versions.NotFound as exc:
            raise HTTPException(404) from exc
        site_lib = templates.site_library(conn, lib)
    data = sites.load_site(cfg, site_id)
    cache: dict[str, list[SectionData]] = {}
    _live(data, {_kind(kind): {target: content}}, cache)
    base = f"{cfg.base_path}/site/{site_id}"
    if kind == "pages":
        page = sites.page_by_id(data, target)
        sections = cache.get(target) or []
        markup = render_page(data, page, sections, site_lib, base=base)
    else:
        found = next(((c, i) for c in data.collections for i in c.items if i.id == target), None)
        if found is None or not found[0].item_page:
            raise HTTPException(404)
        collection, item = found
        page = sites.page_by_id(data, str(collection.item_page))
        markup = render_page(data, page, sites.load_sections(cfg, site_id, page.id), site_lib, base=base, item=item)
    return HTMLResponse(markup, headers={"Content-Security-Policy": page_csp(data), "Cache-Control": "no-store"})
