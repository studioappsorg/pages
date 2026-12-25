"""The visual editor (GrapesJS): a page's design, its blocks, and live blocks drawn for the canvas."""

from __future__ import annotations

import json
import re
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .. import frame, sites, templates, versions, visual
from ..access import site_access
from ..config import Settings
from ..db import now, transaction
from ..render.components import Component, Library, variation_defaults
from ..render.page import SectionData, page_context, render_one, url_resolver
from ..render.safety import resolve_css_urls
from ..render.theme import theme_css
from .deps import library, settings

_EDITOR_IDS = re.compile(r' id="s-[^"]*" data-ps-section="[^"]*"')

router = APIRouter(tags=["visual"], dependencies=[Depends(site_access)])
Cfg = Annotated[Settings, Depends(settings)]
Lib = Annotated[Library, Depends(library)]


def _base(cfg: Settings, site_id: str) -> str:
    return f"{cfg.base_path}/site/{site_id}"


def _site_lib(cfg: Settings, site_id: str, lib: Library) -> Library:
    with sites.site_db(cfg, site_id) as conn:
        return templates.site_library(conn, lib)


def _page_row(cfg: Settings, site_id: str, page_id: str) -> Any:
    with sites.site_db(cfg, site_id) as conn:
        row = conn.execute("SELECT id, is_item_template, design FROM pages WHERE id = ?", (page_id,)).fetchone()
    if row is None:
        raise sites.NotFound(page_id)
    return row


def _drawer(cfg: Settings, site_id: str, page_id: str | None) -> Any:
    """A function that draws one section with the page's context and preview addresses."""
    data = sites.load_site(cfg, site_id)
    page = sites.page_by_id(data, page_id) if page_id else data.pages[0]
    resolve = url_resolver(_base(cfg, site_id))
    shared, _ = page_context(data, page, resolve)

    def draw(component: Component, section: SectionData) -> str:
        # The editor's own ids (id="s-…", data-ps-section) mean nothing on a canvas, and would
        # repeat if the same block went on the page twice.
        return _EDITOR_IDS.sub("", render_one(component, section, data, shared, resolve))

    return draw


@router.get("/sites/{site_id}/pages/{page_id}/design")
def get_design(site_id: str, page_id: str, cfg: Cfg, lib: Lib) -> dict[str, Any]:
    """A visual page's design, ready for the canvas; for a sections page, a starting design made
    from its sections (nothing is changed until the editor saves)."""
    row = _page_row(cfg, site_id, page_id)
    prefix = _base(cfg, site_id) + "/"
    if row["design"]:
        design = json.loads(row["design"])
        project = json.loads(visual.absolutise_project(json.dumps(design["project"]), prefix))
        return {"visual": True, "project": project, "html": ""}
    if row["is_item_template"]:
        raise HTTPException(409, "Item pages are built from sections: they show each item's own content.")
    site_lib = _site_lib(cfg, site_id, lib)
    draw = _drawer(cfg, site_id, page_id)
    sections = sites.load_sections(cfg, site_id, page_id, own=True)

    def static(section: SectionData) -> str:
        component = site_lib.get(section.component_id)
        return draw(component, section) if component else ""

    return {"visual": False, "project": None, "html": visual.seed(sections, site_lib, static)}


class DesignBody(BaseModel):
    project: dict[str, Any]
    html: str = Field(max_length=visual.MAX_DESIGN)
    css: str = Field(default="", max_length=visual.MAX_DESIGN)


@router.put("/sites/{site_id}/pages/{page_id}/design")
def put_design(site_id: str, page_id: str, body: DesignBody, cfg: Cfg, lib: Lib) -> dict[str, Any]:
    row = _page_row(cfg, site_id, page_id)
    if row["is_item_template"]:
        raise HTTPException(409, "Item pages are built from sections.")
    design = visual.clean_design(body.project, body.html, body.css, _base(cfg, site_id) + "/")
    with sites.site_db(cfg, site_id) as conn, transaction(conn):
        conn.execute("UPDATE pages SET design = ?, updated_at = ? WHERE id = ?", (json.dumps(design), now(), page_id))
        versions.checkpoint(conn, "page", page_id)
    ends = frame.placements(_site_lib(cfg, site_id, lib))
    with sites.site_db(cfg, site_id) as conn:
        frame.from_design(conn, page_id, ends)
        frame.spread(conn, page_id, ends)
    return {"saved": True, "sections": len(visual.to_sections(design)) - 1}


@router.delete("/sites/{site_id}/pages/{page_id}/design", status_code=204)
def delete_design(site_id: str, page_id: str, cfg: Cfg) -> Response:
    """Back to the page's sections, as they were before it was designed visually."""
    _page_row(cfg, site_id, page_id)
    with sites.site_db(cfg, site_id) as conn, transaction(conn):
        conn.execute("UPDATE pages SET design = NULL, updated_at = ? WHERE id = ?", (now(), page_id))
        versions.checkpoint(conn, "page", page_id)
    return Response(status_code=204)


class LiveBody(BaseModel):
    component: str = Field(max_length=120)
    values: dict[str, Any] = Field(default_factory=dict)
    variant: str | None = None
    page: str | None = None


@router.post("/sites/{site_id}/live")
def draw_live(site_id: str, body: LiveBody, cfg: Cfg, lib: Lib) -> dict[str, Any]:
    """A live block as it will appear, for the canvas."""
    site_lib = _site_lib(cfg, site_id, lib)
    component = site_lib.get(body.component)
    if component is None:
        raise HTTPException(404, f"{body.component} isn't installed.")
    draw = _drawer(cfg, site_id, body.page)
    markup = draw(component, SectionData("live", component.id, body.values, body.variant))
    return {"html": markup}


@router.get("/sites/{site_id}/design.css")
def design_css(site_id: str, cfg: Cfg, lib: Lib) -> Response:
    """Everything the canvas needs to look like the site: base styles, the theme, every section's styles."""
    from ..render.page import _BASE_CSS

    data = sites.load_site(cfg, site_id)
    resolve = url_resolver(_base(cfg, site_id))
    parts = [_BASE_CSS, theme_css(data.theme, resolve)]
    for c in _site_lib(cfg, site_id, lib).all():
        if c.css.strip():
            parts.append(f".{c.css_class} {{\n{c.css if c.source == 'core' else resolve_css_urls(c.css, resolve)}\n}}")
    # Live blocks are drawn by the server: the canvas shows them, but they can't be edited there.
    parts.append(
        "body { background: var(--ps-bg) !important; color: var(--ps-text); }\n"
        "[data-ps-live] { min-height: 3rem; } [data-ps-live] * { pointer-events: none; }"
    )
    return Response("\n".join(parts), media_type="text/css", headers={"Cache-Control": "no-store"})


@router.get("/sites/{site_id}/writer.css")
def writer_css(site_id: str, cfg: Cfg) -> Response:
    """The site's brand (fonts and colours, light and dark) for the writing editor, scoped to it."""
    data = sites.load_site(cfg, site_id)
    css = theme_css(data.theme, url_resolver(_base(cfg, site_id)))
    css = (
        css.replace(":root[data-theme='dark']", ".ps-writer[data-theme='dark']")
        .replace(":root:not([data-theme='light'])", ".ps-writer:not([data-theme='light'])")
        .replace(":root", ".ps-writer")
    )
    return Response(css, media_type="text/css", headers={"Cache-Control": "no-store"})


@router.get("/sites/{site_id}/blocks")
def blocks(site_id: str, cfg: Cfg, lib: Lib) -> list[dict[str, Any]]:
    """Every section as a block for the canvas: live ones as placeholders, the rest as their HTML
    with the component's starting values."""
    site_lib = _site_lib(cfg, site_id, lib)
    connected = sites.load_site(cfg, site_id).apps
    draw = _drawer(cfg, site_id, None)
    out = []
    for c in site_lib.all():
        needs = {f["app"] for f in c.fields if f["type"] == "studioRef"}
        if not needs <= set(connected) or c.id == "core/article":
            continue
        live = visual.is_live(c)
        if live:  # one block; its layout is chosen in its settings
            content = visual.live_placeholder(c.id, {}, None)
            out.append(
                {"id": c.id, "label": c.name, "category": c.category or "Sections", "live": True, "content": content}
            )
            continue
        # A block for each layout, so a different layout is a different block to drag in.
        for i, v in enumerate(c.variations):
            variant = None if i == 0 else v.id
            content = draw(c, SectionData("b", c.id, variation_defaults(c, variant, {}), variant))
            out.append(
                {
                    "id": c.id if i == 0 else f"{c.id}#{v.id}",
                    "label": c.name if len(c.variations) == 1 else f"{c.name}: {v.name}",
                    "category": c.category or "Sections",
                    "live": False,
                    "content": content,
                }
            )
    return out
