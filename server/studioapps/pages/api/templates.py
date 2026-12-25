"""Templates: the installed ones, uploading, details, previews, activating, new sites, adding a
template's pages, and exporting a site as a template."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from .. import frame, sites, templates
from ..access import SiteUser, site_access
from ..auth import Owner, SignedIn
from ..config import Settings
from ..render.components import Library
from ..render.page import render_page, url_resolver
from .deps import library, settings
from .sites import page_csp

router = APIRouter(tags=["templates"], dependencies=[Depends(site_access)])
Cfg = Annotated[Settings, Depends(settings)]
Lib = Annotated[Library, Depends(library)]


def _found(cfg: Settings, tid: str) -> None:
    try:
        templates.template_folder(cfg, tid)
    except LookupError as exc:
        raise sites.NotFound(tid) from exc


def _active(cfg: Settings) -> dict[str, list[str]]:
    """Which sites use which template, by template id."""
    out: dict[str, list[str]] = {}
    for site in sites.list_sites(cfg):
        with sites.site_db(cfg, site["id"]) as conn:
            row = conn.execute("SELECT template_id FROM site").fetchone()
        if row and row["template_id"]:
            out.setdefault(row["template_id"], []).append(site["id"])
    return out


@router.get("/templates")
def list_templates(cfg: Cfg) -> list[dict[str, Any]]:
    active = _active(cfg)
    return [t | {"active_on": active.get(t["id"], [])} for t in templates.list_installed(cfg)]


@router.post("/templates/upload", status_code=201)
async def upload(file: UploadFile, cfg: Cfg, lib: Lib, _: Owner) -> JSONResponse:
    data = await file.read(templates.MAX_ZIP + 1)
    try:
        clean, report = templates.install_zip(cfg, data, lib)
    except templates.TemplateProblem as exc:
        return JSONResponse(
            {"type": "about:blank", "title": "Can't install this template", "status": 422,
             "detail": "; ".join(exc.report.errors[:5]), "report": exc.report.as_dict()},
            status_code=422, media_type="application/problem+json",
        )  # fmt: skip
    return JSONResponse({"template": {"id": clean["id"], "name": clean["name"], "version": clean["version"]},
                         "report": report.as_dict()}, status_code=201)  # fmt: skip


@router.get("/templates/{tid}")
def template_details(tid: str, cfg: Cfg, lib: Lib) -> dict[str, Any]:
    _found(cfg, tid)
    return templates.details(cfg, tid, lib) | {"active_on": _active(cfg).get(tid, [])}


@router.get("/templates/{tid}/screenshot")
def screenshot(tid: str, cfg: Cfg) -> FileResponse:
    _found(cfg, tid)
    return FileResponse(templates.screenshot_path(cfg, tid), headers={"Cache-Control": "no-cache"})


@router.get("/templates/{tid}/files/assets/{path:path}")
def template_asset(tid: str, path: str, cfg: Cfg) -> FileResponse:
    """A template's own assets (its fonts and images), for previews before it's activated."""
    _found(cfg, tid)
    root = (templates.template_folder(cfg, tid) / "assets").resolve()
    file = (root / path).resolve()
    if not file.is_file() or not file.is_relative_to(root):
        raise HTTPException(404)
    return FileResponse(file, headers={"X-Content-Type-Options": "nosniff"})


@router.delete("/templates/{tid}", status_code=204)
def delete_template(tid: str, cfg: Cfg, _: Owner) -> None:
    _found(cfg, tid)
    templates.uninstall(cfg, tid)


# --------------------------------------------------------------------------- on a site


@router.get("/sites/{site_id}/components")
def site_components(site_id: str, cfg: Cfg, lib: Lib) -> list[dict[str, Any]]:
    """The palette for this site: the core library plus the components its templates brought.
    Sections that embed another Studio app are marked unavailable until that app is connected
    (the palette leaves them out; sections already on a page can still be edited)."""
    connected = sites.load_site(cfg, site_id).apps
    with sites.site_db(cfg, site_id) as conn:
        return [
            c.summary() | {"needs": needs, "available": all(app in connected for app in needs)}
            for c in templates.site_library(conn, lib).all()
            for needs in [sorted({f["app"] for f in c.fields if f["type"] == "studioRef"})]
        ]


@router.get("/sites/{site_id}/preview/template/{tid}", response_class=HTMLResponse)
def preview_with_template(site_id: str, tid: str, cfg: Cfg, lib: Lib, page: str | None = None) -> HTMLResponse:
    """This site's content in another template's design, before activating it."""
    _found(cfg, tid)
    data = sites.load_site(cfg, site_id)
    target = sites.page_by_id(data, page) if page else next((p for p in data.pages if p.slug == "/"), data.pages[0])
    template = templates.load(cfg, tid)
    data.theme = template["theme"]
    with sites.site_db(cfg, site_id) as conn:
        current = templates.site_library(conn, lib)
    combined = current.with_extra(templates.library_for(cfg, tid, lib).all())
    font_base = url_resolver(f"{cfg.base_path}/api/v1/templates/{tid}/files")
    html = render_page(data, target, sites.load_sections(cfg, site_id, target.id), combined,
                       base=f"{cfg.base_path}/site/{site_id}", theme_resolve=font_base)  # fmt: skip
    return HTMLResponse(html, headers={"Content-Security-Policy": page_csp(data), "Cache-Control": "no-store"})


class TemplateRef(BaseModel):
    template: str = Field(max_length=100)


class Activate(TemplateRef):
    mapping: dict[str, str] = Field(default_factory=dict)


@router.post("/sites/{site_id}/activate/plan")
def activation_plan(site_id: str, body: TemplateRef, cfg: Cfg, lib: Lib) -> dict[str, Any]:
    _found(cfg, body.template)
    with sites.site_db(cfg, site_id) as conn:
        return templates.activation_plan(conn, cfg, body.template, lib)


@router.post("/sites/{site_id}/activate")
def activate(site_id: str, body: Activate, cfg: Cfg, lib: Lib, _: SiteUser) -> dict[str, Any]:
    _found(cfg, body.template)
    with sites.site_db(cfg, site_id) as conn:
        templates.activate(conn, cfg, site_id, body.template, body.mapping, lib)
    return {"template": body.template}


class NewSite(TemplateRef):
    name: str | None = Field(default=None, max_length=120)


@router.post("/sites", status_code=201)
def create_site(body: NewSite, cfg: Cfg, lib: Lib, _: Owner) -> dict[str, Any]:
    _found(cfg, body.template)
    site_id = sites.create_from_template_folder(cfg, templates.template_folder(cfg, body.template), body.name)
    frame.settle_site(cfg, site_id, lib)
    return sites.get_site(cfg, site_id)


class ImportPages(TemplateRef):
    pages: list[str] = Field(max_length=200)


@router.post("/sites/{site_id}/pages/import", status_code=201)
def import_pages(site_id: str, body: ImportPages, cfg: Cfg, lib: Lib, _: SignedIn) -> dict[str, list[str]]:
    _found(cfg, body.template)
    with sites.site_db(cfg, site_id) as conn:
        added = templates.import_pages(conn, cfg, site_id, body.template, body.pages)
        frame.adopt(conn, added, frame.placements(templates.site_library(conn, lib)))
        return {"pages": added}


class Export(BaseModel):
    name: str = Field(max_length=80)
    id: str = Field(max_length=100)
    version: str = Field(default="1.0.0", max_length=20)
    description: str = Field(default="", max_length=500)
    author: str = Field(default="", max_length=120)
    license: str = Field(default="", max_length=60)
    pages: list[str] | None = None
    with_content: bool = True


@router.post("/sites/{site_id}/export")
def export(site_id: str, body: Export, cfg: Cfg, lib: Lib, user: SiteUser) -> Response:
    with sites.site_db(cfg, site_id) as conn:
        data, filename = templates.export_site(
            conn, cfg, site_id, lib, name=body.name, template_id=body.id, version=body.version,
            description=body.description, author=body.author or user.name, license_=body.license,
            page_ids=body.pages, with_content=body.with_content,
        )  # fmt: skip
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})  # fmt: skip
