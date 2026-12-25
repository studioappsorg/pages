"""Sites, pages and sections, and the page preview."""

from __future__ import annotations

import json
import mimetypes
import re
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from .. import editing, frame, sites, templates
from ..access import SiteUser, role_of, site_access
from ..config import Settings
from ..integrations import frame_origins
from ..render.components import Component, Library, sample_values, variation_defaults
from ..render.page import SectionData, SiteData, render_page
from ..render.theme import normalise_theme
from .deps import library, settings

router = APIRouter(tags=["sites"], dependencies=[Depends(site_access)])
Cfg = Annotated[Settings, Depends(settings)]
Lib = Annotated[Library, Depends(library)]

# Published pages carry no scripts, so the preview forbids them outright.
PAGE_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' https: data:; "
    "font-src 'self' https:; "
    "media-src 'self' https:; frame-ancestors 'self'; base-uri 'none'; form-action 'self' https:"
)


# What the Video and Map sections load once a visitor asks for it.
EMBED_ORIGINS = ("https://www.youtube-nocookie.com", "https://player.vimeo.com", "https://www.google.com")


def page_csp(site: SiteData | None = None) -> str:
    """The preview's policy: scripts only from the app itself (the runner, section scripts and known
    libraries, never inline); calls to the app itself (connections) and the public APIs the site lists;
    and frames only from a connected Forms and the players and map that sections open."""
    frames = " ".join([*EMBED_ORIGINS, *(frame_origins(site.apps) if site else [])])
    reach = " ".join(["'self'", *(site.fetch_origins if site else [])])
    return PAGE_CSP + f"; connect-src {reach}; frame-src {frames}"


_SCRIPT_TAG = re.compile(r"<script\b[^>]*>.*?</script>", re.S)
_IMAGE_TYPES = {"image/webp", "image/png", "image/jpeg", "image/gif", "image/avif", "image/svg+xml"}


def _site_lib(cfg: Settings, site_id: str, lib: Library) -> Library:
    with sites.site_db(cfg, site_id) as conn:
        return templates.site_library(conn, lib)


def _component(lib: Library, cid: str) -> Component:
    component = lib.get(cid)
    if component is None:
        raise HTTPException(422, f"There's no component called {cid}.")
    return component


def _variant(component: Component, variant: str | None) -> str | None:
    """What a section stores for a chosen variation (nothing for the default)."""
    try:
        return component.stored_variant(variant)
    except KeyError:
        raise HTTPException(422, f"{component.name} has no layout called {variant}.") from None


# --------------------------------------------------------------------------- sites


@router.get("/sites")
def list_sites(cfg: Cfg, user: SiteUser) -> list[dict[str, Any]]:
    return sites.list_sites(cfg, None if user.is_owner else user.id)


@router.get("/sites/{site_id}")
def get_site(site_id: str, cfg: Cfg, request: Request) -> dict[str, Any]:
    site = sites.get_site(cfg, site_id)
    data = sites.load_site(cfg, site_id)
    return site | {
        "theme": data.theme, "globals": data.globals, "preview_base": f"{cfg.base_path}/site/{site_id}",
        "role": role_of(request),
    }  # fmt: skip


@router.get("/sites/{site_id}/assets")
def list_assets(site_id: str, cfg: Cfg) -> list[dict[str, Any]]:
    """The site's images and files (uploading arrives with the media library in 0.3)."""
    sites.get_site(cfg, site_id)
    root = sites.assets_dir(cfg, site_id)
    found: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*")) if root.is_dir() else []:
        if path.is_file() and not path.name.startswith("."):
            mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            rel = path.relative_to(root).as_posix()
            found.append(
                {
                    "path": f"assets/{rel}",
                    "name": rel,
                    "mime": mime,
                    "image": mime in _IMAGE_TYPES,
                    "size": path.stat().st_size,
                }
            )
    return found


# --------------------------------------------------------------------------- pages


class NewPage(BaseModel):
    title: str = Field(max_length=200)
    slug: str | None = Field(default=None, max_length=200)


class PageChanges(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    slug: str | None = Field(default=None, max_length=200)
    status: str | None = None
    seo: dict[str, Any] | None = None
    blog: dict[str, Any] | None = None
    """Blog page settings: {"collection", "category", "tag", "archives"} ({} for an ordinary page)."""


class Order(BaseModel):
    ids: list[str] = Field(max_length=2000)


@router.get("/sites/{site_id}/pages")
def list_pages(site_id: str, cfg: Cfg) -> list[dict[str, Any]]:
    sites.get_site(cfg, site_id)
    return sites.page_summaries(cfg, site_id)


@router.post("/sites/{site_id}/pages", status_code=201)
def create_page(site_id: str, body: NewPage, cfg: Cfg, lib: Lib) -> dict[str, Any]:
    """A new page starts with the home page's navigation and footer, so it fits the site."""
    lib = _site_lib(cfg, site_id, lib)
    with sites.site_db(cfg, site_id) as conn:
        page_id = editing.create_page(conn, body.title, body.slug)
        home = conn.execute("SELECT id FROM pages WHERE slug = '/'").fetchone()
        if home:
            header_count = 0
            for row in conn.execute(
                "SELECT id, component_id FROM sections WHERE page_id = ? ORDER BY sort", (home["id"],)
            ).fetchall():
                component = lib.get(row["component_id"])
                if component and component.placement in ("header", "footer"):
                    editing.copy_section(conn, row["id"], page_id)
                    header_count += component.placement == "header"
            heading = next((c for c in lib.all() if c.id == "core/page-header"), None)
            if heading:
                editing.add_section(
                    conn, page_id, heading.id, heading.version, {"heading": body.title.strip()}, None, header_count
                )
    return get_page(site_id, page_id, cfg)


@router.put("/sites/{site_id}/pages/order", status_code=204)
def order_pages(site_id: str, body: Order, cfg: Cfg) -> None:
    with sites.site_db(cfg, site_id) as conn:
        editing.order_pages(conn, body.ids)


@router.get("/sites/{site_id}/pages/{page_id}")
def get_page(site_id: str, page_id: str, cfg: Cfg) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        page = conn.execute(
            "SELECT id, slug, title, seo, status, updated_at, is_item_template, blog, hold, live_version,"
            " design IS NOT NULL AS visual"
            " FROM pages WHERE id = ?",
            (page_id,),
        ).fetchone()
        if page is None:
            raise sites.NotFound(page_id)
        rows = conn.execute(
            'SELECT id, page_id, component_id, "values", variant, sort FROM sections WHERE page_id = ? ORDER BY sort',
            (page_id,),
        ).fetchall()
    return {
        "id": page["id"],
        "slug": page["slug"],
        "title": page["title"],
        "status": page["status"],
        "seo": json.loads(page["seo"] or "{}"),
        "blog": json.loads(page["blog"] or "{}"),
        "hold": bool(page["hold"]),
        "live": bool(page["live_version"]),
        "updated_at": page["updated_at"],
        "visual": bool(page["visual"]),
        "is_item_template": bool(page["is_item_template"]),
        "sections": [editing.section_dict(r) for r in rows],
    }


@router.patch("/sites/{site_id}/pages/{page_id}")
def update_page(site_id: str, page_id: str, body: PageChanges, cfg: Cfg) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        editing.update_page(conn, page_id, body.model_dump(exclude_none=True))
    return get_page(site_id, page_id, cfg)


@router.delete("/sites/{site_id}/pages/{page_id}", status_code=204)
def delete_page(site_id: str, page_id: str, cfg: Cfg) -> None:
    with sites.site_db(cfg, site_id) as conn:
        editing.delete_page(conn, page_id)


class Gone(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=2000)


@router.post("/sites/{site_id}/pages/delete", status_code=204)
def delete_pages(site_id: str, body: Gone, cfg: Cfg) -> None:
    """Several pages at once: all of them, or (when one can't be) none."""
    with sites.site_db(cfg, site_id) as conn:
        editing.delete_pages(conn, body.ids)


@router.post("/sites/{site_id}/pages/{page_id}/duplicate", status_code=201)
def duplicate_page(site_id: str, page_id: str, cfg: Cfg) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        new_page = editing.duplicate_page(conn, page_id)
    return get_page(site_id, new_page, cfg)


# --------------------------------------------------------------------------- sections


def _share_frame(conn: Any, lib: Library, page_id: str, component_id: str) -> None:
    """The navigation bar and footer are on every page: a change to either goes to all of them."""
    ends = frame.placements(templates.site_library(conn, lib))
    if component_id in ends:
        frame.spread(conn, page_id, ends)


class NewSection(BaseModel):
    component: str = Field(max_length=80)
    values: dict[str, Any] = Field(default_factory=dict)
    variant: str | None = Field(default=None, max_length=40)
    position: int | None = None


class SectionChanges(BaseModel):
    values: dict[str, Any] | None = None
    variant: str | None = Field(default=None, max_length=40)
    clear_variant: bool = False


class CopyTo(BaseModel):
    page_id: str | None = None


@router.post("/sites/{site_id}/pages/{page_id}/sections", status_code=201)
def add_section(site_id: str, page_id: str, body: NewSection, cfg: Cfg, lib: Lib) -> dict[str, Any]:
    component = _component(_site_lib(cfg, site_id, lib), body.component)
    # Start from the component's defaults, so what's stored is what you see.
    variant = _variant(component, body.variant)
    values = {f["key"]: f["default"] for f in component.fields_for(variant) if "default" in f} | body.values
    # An announcement goes above everything, wherever on the page it was asked for.
    position = 0 if component.id == "core/announcement" else body.position
    with sites.site_db(cfg, site_id) as conn:
        section_id = editing.add_section(
            conn, page_id, component.id, component.version, values, variant, position,
        )  # fmt: skip
        _share_frame(conn, lib, page_id, component.id)
        return editing.section_dict(editing.section_row(conn, section_id))


@router.put("/sites/{site_id}/pages/{page_id}/sections/order", status_code=204)
def order_sections(site_id: str, page_id: str, body: Order, cfg: Cfg, lib: Lib) -> None:
    with sites.site_db(cfg, site_id) as conn:
        editing.order_sections(conn, page_id, body.ids)
        frame.spread(conn, page_id, frame.placements(templates.site_library(conn, lib)))


@router.patch("/sites/{site_id}/sections/{section_id}")
def update_section(site_id: str, section_id: str, body: SectionChanges, cfg: Cfg, lib: Lib) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        row = editing.section_row(conn, section_id)
        changes: dict[str, Any] = {}
        if body.values is not None:
            changes["values"] = body.values
        if body.clear_variant:
            changes["variant"] = None
        elif body.variant is not None:
            component = _component(_site_lib(cfg, site_id, lib), row["component_id"])
            changes["variant"] = _variant(component, body.variant)
            # The content stays; a layout with fields of its own starts them at their defaults.
            current = changes.get("values", json.loads(row["values"] or "{}"))
            changes["values"] = variation_defaults(component, changes["variant"], current)
        editing.update_section(conn, section_id, changes)
        _share_frame(conn, lib, row["page_id"], row["component_id"])
        return editing.section_dict(editing.section_row(conn, section_id))


@router.delete("/sites/{site_id}/sections/{section_id}", status_code=204)
def delete_section(site_id: str, section_id: str, cfg: Cfg, lib: Lib) -> None:
    with sites.site_db(cfg, site_id) as conn:
        row = editing.section_row(conn, section_id)
        editing.delete_section(conn, section_id)
        _share_frame(conn, lib, row["page_id"], row["component_id"])


@router.post("/sites/{site_id}/sections/{section_id}/copy", status_code=201)
def copy_section(site_id: str, section_id: str, body: CopyTo, cfg: Cfg, lib: Lib) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        new_section = editing.copy_section(conn, section_id, body.page_id)
        copied = editing.section_row(conn, new_section)
        _share_frame(conn, lib, copied["page_id"], copied["component_id"])
        return editing.section_dict(copied)


# --------------------------------------------------------------------------- preview


class PreviewSection(BaseModel):
    id: str = Field(default="draft", max_length=40)
    component: str = Field(max_length=80)
    values: dict[str, Any] = Field(default_factory=dict)
    variant: str | None = None


class PreviewBody(BaseModel):
    page: str
    sections: list[PreviewSection] | None = Field(default=None, max_length=500)
    theme: dict[str, Any] | None = None
    """A theme to try out (the theme editor), instead of the saved one."""


def _html(html: str, site: SiteData) -> HTMLResponse:
    return HTMLResponse(html, headers={"Content-Security-Policy": page_csp(site), "Cache-Control": "no-store"})


class LayoutsBody(BaseModel):
    component: str = Field(max_length=80)
    page: str = Field(max_length=80)
    values: dict[str, Any] | None = None
    """The section's own content, to see it in each layout; sample content when there's none yet."""


@router.post("/sites/{site_id}/layouts")
def layouts(site_id: str, body: LayoutsBody, cfg: Cfg, lib: Lib) -> dict[str, Any]:
    """A section type's layouts (variations), each drawn with the content and the site's brand, as
    small pages the editor shows as pictures to choose from."""
    data = sites.load_site(cfg, site_id)
    page = sites.page_by_id(data, body.page)
    library = _site_lib(cfg, site_id, lib)
    component = _component(library, body.component)
    images = [p for p, m in data.media.items() if m.get("mime", "image/").startswith("image/")]
    images += [a["path"] for a in list_assets(site_id, cfg) if a["image"]]
    values = sample_values(component, images[0] if images else "")
    if body.values is not None:
        # The section's own content, with sample content only where it's still empty, so the
        # layouts can be told apart (nothing here is saved).
        values |= {k: v for k, v in body.values.items() if v not in ("", None, [], {})}
    base = f"{cfg.base_path}/site/{site_id}"
    out = []
    for i, v in enumerate(component.variations):
        variant = None if i == 0 else v.id
        section = SectionData("layout", component.id, variation_defaults(component, variant, values), variant)
        drawn = _SCRIPT_TAG.sub("", render_page(data, page, [section], library, base=base))  # pictures: no scripts
        out.append({**v.summary(i == 0), "html": drawn})
    return {"component": component.id, "variations": out}


@router.get("/sites/{site_id}/preview/{page_id}", response_class=HTMLResponse)
def preview(site_id: str, page_id: str, cfg: Cfg, lib: Lib) -> HTMLResponse:
    data = sites.load_site(cfg, site_id)
    page = sites.page_by_id(data, page_id)
    sections = sites.load_sections(cfg, site_id, page.id)
    return _html(
        render_page(data, page, sections, _site_lib(cfg, site_id, lib), base=f"{cfg.base_path}/site/{site_id}"), data
    )


@router.post("/sites/{site_id}/preview", response_class=HTMLResponse)
def preview_draft(site_id: str, body: PreviewBody, cfg: Cfg, lib: Lib) -> HTMLResponse:
    """The page as it would look with these sections: the editor sends what's on screen, saved or
    not, so the preview keeps up with typing."""
    data = sites.load_site(cfg, site_id)
    page = sites.page_by_id(data, body.page)
    if body.theme is not None:
        data.theme = normalise_theme(body.theme)
    if body.sections is None:
        sections = sites.load_sections(cfg, site_id, page.id)
    else:
        sections = [SectionData(s.id, s.component, s.values, s.variant) for s in body.sections]
    return _html(
        render_page(data, page, sections, _site_lib(cfg, site_id, lib), base=f"{cfg.base_path}/site/{site_id}"), data
    )
