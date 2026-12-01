"""The section builder: open a layout as editable HTML, preview it in the brand (light and dark),
save it to Your sections, and remove what was saved there."""

from __future__ import annotations

import re
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from .. import own_sections, sites, templates
from ..access import site_access
from ..builder import (
    BuilderError,
    Contract,
    Unsupported,
    apply_classes,
    builder_css,
    from_builder,
    parse_html,
    serialise,
    to_builder,
)
from ..builder import _rules as css_rules
from ..config import Settings
from ..packs import PackProblem
from ..render import placeholders as ph
from ..render.components import Component, ComponentError, Library, parse_component, sample_values, variation_defaults
from ..render.fields import FieldError, check_fields, prepare
from ..render.items import list_values
from ..render.page import SectionData, page_context, render_page, url_resolver
from ..render.safety import check_css, clean_component_html
from .deps import library, settings

router = APIRouter(tags=["builder"], dependencies=[Depends(site_access)])
Cfg = Annotated[Settings, Depends(settings)]
Lib = Annotated[Library, Depends(library)]

_SCRIPT_TAG = re.compile(r"<script\b[^>]*>.*?</script>", re.S)
_B_CLASS = re.compile(r"^b-([a-z][\w-]*)$")
MAX = 400_000


def _site_lib(cfg: Settings, site_id: str, lib: Library) -> Library:
    with sites.site_db(cfg, site_id) as conn:
        return templates.site_library(conn, lib)


def _problem(problems: list[str], title: str = "Can't save this layout", status: int = 422) -> JSONResponse:
    return JSONResponse(
        {"type": "about:blank", "title": title, "status": status, "detail": " ".join(problems), "problems": problems},
        status_code=status,
    )


def _image(cfg: Settings, site_id: str) -> str:
    data = sites.load_site(cfg, site_id)
    images = [p for p, m in data.media.items() if str(m.get("mime", "image/")).startswith("image/")]
    return images[0] if images else ""


def _values(cfg: Settings, site_id: str, component: Component, variant: str | None) -> dict[str, Any]:
    """Sample content, ready for the placeholder renderer, with addresses for the editor."""
    fields = component.fields_for(variant)
    raw = variation_defaults(component, variant, sample_values(component, _image(cfg, site_id)))
    resolve = url_resolver(f"{cfg.base_path}/site/{site_id}")
    data = sites.load_site(cfg, site_id)
    shared, _ = page_context(data, data.pages[0], resolve)
    context = {k: v for k, v in shared.items() if not k.startswith("_")}
    values = {**context, **prepare(fields, raw, resolve)}
    for f in fields:
        if f["type"] == "collection":
            # Posts to show while designing: the site's newest, or stand-ins.
            values[f["key"]] = _sample_posts(data, resolve)
            if any(x["key"] == "perPage" for x in fields):
                values["pager"] = {"mode": "numbers", "pages": 4}
    return values


def _sample_posts(data: Any, resolve: Any) -> list[dict[str, Any]]:
    for collection in data.collections:
        items = list_values(collection, {"limit": 3}, resolve, data.media)
        if items:
            return [
                {k: (str(v) if isinstance(v, ph.Markup) else v) for k, v in i.items() if not k.startswith("_")}
                for i in items
            ]
    return [
        {"title": f"A post's title, {n}", "summary": "A sentence or two from the post, to draw readers in.",
         "date": f"{n} December 2026", "dateISO": f"2026-12-0{n}", "author": "Author", "category": "Category",
         "url": "#", "categoryUrl": "#", "cover": ""}
        for n in (1, 2, 3)
    ]  # fmt: skip


def split_css(css: str) -> tuple[str, str]:
    """A saved layout's styles: `(builder rules as #id rules, everything else)`."""
    mine: list[str] = []
    kept: list[str] = []

    def one(prelude: str, body: str) -> tuple[str | None, str | None]:
        sels = [s.strip() for s in prelude.split(",")]
        ids = [re.match(r"^\.b-([a-z][\w-]*)(:[a-z-]+)?$", s) for s in sels]
        if all(ids):
            return ", ".join("#" + m.group(1) + (m.group(2) or "") for m in ids if m) + " { " + body + " }", None
        return None, prelude + " { " + body + " }"

    for prelude, body in css_rules(css):
        if prelude.startswith("@media"):
            inner_mine, inner_kept = [], []
            for p2, b2 in css_rules(body):
                m, k = one(p2, b2)
                if m:
                    inner_mine.append(m)
                if k:
                    inner_kept.append(k)
            if inner_mine:
                mine.append(prelude + " { " + " ".join(inner_mine) + " }")
            if inner_kept:
                kept.append(prelude + " {\n  " + "\n  ".join(inner_kept) + "\n}")
            continue
        m, k = one(prelude, body)
        if m:
            mine.append(m)
        if k:
            kept.append(k)
    return "\n".join(mine), "\n".join(kept)


def _ids_back(html: str) -> str:
    """The builder's classes (b-…) back into ids, so their styles can be edited again."""
    root = parse_html(html)

    def walk(nodes: list[Any]) -> None:
        for n in nodes:
            if isinstance(n, str):
                continue
            classes = (n.get("class") or "").split()
            found = [c for c in classes if _B_CLASS.match(c)]
            if found and n.get("id") is None:
                n.set("id", found[0][2:])
                rest = [c for c in classes if c != found[0]]
                if rest:
                    n.set("class", " ".join(rest))
                else:
                    n.drop("class")
            walk(n.children)

    walk(root.children)
    return serialise(root.children)


# --------------------------------------------------------------------------- opening


class NewType(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    category: str = Field(default="Your sections", max_length=40)
    fields: list[dict[str, Any]] = Field(default_factory=list, max_length=60)


class OpenBody(BaseModel):
    type: str | None = Field(default=None, max_length=120)
    layout: str | None = Field(default=None, max_length=80)
    """A layout to start from (its id), or none for a blank section."""
    newType: NewType | None = None


BLANK = '<section class="own" id="iown"><div class="ps-container"></div></section>'
BLANK_CSS = "#iown { padding-top: var(--ps-space-xl); padding-bottom: var(--ps-space-xl); }"
"""A blank section: the site's width, with the brand's space above and below (both can be changed)."""


@router.post("/sites/{site_id}/builder/open", response_model=None)
def open_layout(site_id: str, body: OpenBody, cfg: Cfg, lib: Lib) -> dict[str, Any] | JSONResponse:
    """A layout (or a blank section) as HTML the builder can edit, with its fields and styles."""
    site_lib = _site_lib(cfg, site_id, lib)
    mine = own_sections.own_layouts(lib.packs.get(own_sections.PACK_ID))
    if body.newType is not None:
        try:
            check_fields(body.newType.fields, "fields")
        except FieldError as exc:
            return _problem([str(exc)], "Check the fields")
        draft = parse_component(
            {"id": "own/draft", "version": "1.0.0", "name": body.newType.name, "fields": body.newType.fields,
             "html": BLANK, "variations": [{"id": "standard", "name": "Standard"}]},
            "pack",
        )  # fmt: skip
        return {
            "type": {"id": None, "name": body.newType.name, "own": True, "fields": body.newType.fields,
                     "category": body.newType.category, "cssClass": "ps-c-own-draft"},
            "layout": {"id": None, "from": None, "name": "Standard", "own": True, "fields": []},
            "rootClass": "ps-section ps-c-own-draft",
            "html": BLANK, "css": BLANK_CSS, "keptCss": "",
            "values": _values(cfg, site_id, draft, None),
        }  # fmt: skip
    if not body.type:
        raise HTTPException(422, "Choose a section type, or start a new one.")
    component = site_lib.get(body.type)
    if component is None:
        raise HTTPException(404, f"{body.type} isn't installed.")
    if component.source == "template":
        return _problem(
            ["Sections that came with a template belong to its sites; export it as a pack to build on it."],
            "Can't open this section type",
        )
    index = next((i for i, v in enumerate(component.variations) if v.id == body.layout), None)
    if body.layout is not None and index is None:
        raise HTTPException(404, f"{component.name} has no layout called {body.layout}.")
    variant = None if not index else component.variations[index].id
    values = _values(cfg, site_id, component, variant)
    own_type = own_sections.is_own_type(component.id)
    if index is None:
        source_html, css, kept, name, layout_id, source = BLANK, BLANK_CSS, "", "", None, None
        own = False
    else:
        v = component.variations[index]
        own = (component.id, v.id) in mine
        try:
            source_html = to_builder(v.html, values)
        except Unsupported as exc:
            return _problem(
                [
                    f"This layout can't be shown in the builder: {exc}. Its files can be changed by hand: export it as a pack."
                ],
                "Can't open this layout",
            )
        css, kept = split_css(v.css) if own else ("", v.css)
        if own:
            source_html = _ids_back(source_html)
        name = v.name if own else f"{v.name} (copy)"
        layout_id, source = (v.id if own else None), v.id
    root_class = f"ps-section {component.css_class}" + (f" ps-v-{source}" if source else "")
    return {
        "type": {"id": component.id, "name": component.name, "own": own_type, "fields": component.fields,
                 "category": component.category, "cssClass": component.css_class},
        "layout": {"id": layout_id, "from": source, "name": name, "own": own,
                   "fields": component.variations[index].fields if index is not None else []},
        "rootClass": root_class, "html": source_html, "css": css, "keptCss": kept, "values": values,
    }  # fmt: skip


# --------------------------------------------------------------------------- draft → layout


class DraftBody(BaseModel):
    type: str | None = Field(default=None, max_length=120)
    newType: NewType | None = None
    layoutId: str | None = Field(default=None, max_length=80)
    """The layout being changed (one of yours); none to save a new one."""
    name: str = Field(default="", max_length=60)
    html: str = Field(max_length=MAX)
    css: str = Field(default="", max_length=MAX)
    keptCss: str = Field(default="", max_length=MAX)
    fields: list[dict[str, Any]] = Field(default_factory=list, max_length=60)
    """Fields this layout adds to its type's."""


def _contract(body: DraftBody, site_lib: Library) -> tuple[Component | None, list[dict[str, Any]]]:
    if body.newType is not None:
        return None, list(body.newType.fields)
    component = site_lib.get(body.type or "")
    if component is None:
        raise HTTPException(404, f"{body.type} isn't installed.")
    return component, [*component.fields, *body.fields]


def _layout(body: DraftBody, contract: list[dict[str, Any]]) -> own_sections.Layout:
    """The draft as a layout: its template and styles, or BuilderError with what's wrong."""
    rules, ids = builder_css(body.css)
    template = from_builder(apply_classes(body.html, ids), Contract(contract))
    css = "\n".join(part for part in (body.keptCss.strip(), rules) if part)
    return own_sections.Layout(name=body.name.strip() or "Layout", html=template, css=css, fields=body.fields)


@router.post("/sites/{site_id}/builder/preview", response_model=None)
def preview(site_id: str, body: DraftBody, cfg: Cfg, lib: Lib) -> dict[str, Any] | JSONResponse:
    """The draft as it will look on a page, light and dark, and anything that would stop it saving."""
    site_lib = _site_lib(cfg, site_id, lib)
    component, contract = _contract(body, site_lib)
    try:
        layout = _layout(body, contract)
    except BuilderError as exc:
        return {"light": "", "dark": "", "problems": exc.problems, "template": ""}
    problems = own_sections.check_layout(layout)
    html, removed = clean_component_html(layout.html, scripting=False)
    problems += [f"Left out: {r}." for r in removed]
    if check_css(layout.css):
        return {"light": "", "dark": "", "problems": problems, "template": html}
    try:
        draft = parse_component(
            {"id": component.id if component else "own/draft", "version": "1.0.0",
             "name": component.name if component else "Draft",
             "fields": [*contract] if component is None else component.fields,
             "html": html, "css": component.base_css if component else "",
             "variations": [{"id": "draft", "name": "Draft", "html": html, "css": layout.css,
                             "fields": list(body.fields)}]},
            "pack",
        )  # fmt: skip
    except (ComponentError, ph.TemplateError) as exc:
        return {"light": "", "dark": "", "problems": [*problems, str(exc)], "template": html}
    data = sites.load_site(cfg, site_id)
    page = data.pages[0]
    values = variation_defaults(draft, None, sample_values(draft, _image(cfg, site_id)))
    for f in draft.fields:
        if f["type"] == "collection" and not values.get(f["key"]) and data.collections:
            values[f["key"]] = data.collections[0].id  # posts to show: the site's first collection
    drawn = render_page(
        data, page, [SectionData("draft", draft.id, values, None)], site_lib.with_extra([draft]),
        base=f"{cfg.base_path}/site/{site_id}",
    )  # fmt: skip
    drawn = _SCRIPT_TAG.sub("", drawn)
    dark = re.sub(r"<html\b", '<html data-theme="dark"', drawn, count=1)
    light = re.sub(r"<html\b", '<html data-theme="light"', drawn, count=1)
    return {"light": light, "dark": dark, "problems": problems, "template": html}


@router.post("/sites/{site_id}/builder/save", response_model=None)
def save(site_id: str, body: DraftBody, cfg: Cfg, lib: Lib) -> dict[str, Any] | JSONResponse:
    """Save the draft to Your sections: a new layout (or a new section type), or a change to one
    of yours."""
    site_lib = _site_lib(cfg, site_id, lib)
    component, contract = _contract(body, site_lib)
    try:
        layout = _layout(body, contract)
    except BuilderError as exc:
        return _problem(exc.problems)
    try:
        type_id, layout_id = own_sections.save_layout(
            cfg, lib, own_sections.known_for(lib) if component is None else site_lib,
            type_id=component.id if component else "", layout=layout, layout_id=body.layoutId,
            new_type=body.newType.model_dump() if body.newType else None,
        )  # fmt: skip
    except own_sections.SaveProblem as exc:
        return _problem(exc.problems)
    except PackProblem as exc:
        return _problem(exc.report.errors or [str(exc)])
    return {"type": type_id, "layout": layout_id}


class FieldsBody(BaseModel):
    type: str = Field(max_length=120)
    fields: list[dict[str, Any]] = Field(max_length=60)


@router.put("/sites/{site_id}/builder/fields", response_model=None)
def set_fields(site_id: str, body: FieldsBody, cfg: Cfg, lib: Lib) -> dict[str, Any] | JSONResponse:
    """Change the fields of one of your own section types."""
    sites.load_site(cfg, site_id)
    try:
        own_sections.set_type_fields(cfg, lib, body.type, body.fields)
    except own_sections.SaveProblem as exc:
        return _problem(exc.problems, "Can't change the fields")
    except PackProblem as exc:
        return _problem(exc.report.errors or [str(exc)], "Can't change the fields")
    return {"saved": True}


@router.delete("/sites/{site_id}/builder/layout", status_code=204)
def remove(
    site_id: str,
    cfg: Cfg,
    lib: Lib,
    type: Annotated[str, Query(max_length=120)],
    layout: Annotated[str, Query(max_length=80)],
) -> Response:
    """Remove one of your layouts (a type of your own goes with its last layout). Sections that used
    it show their type's first layout."""
    sites.load_site(cfg, site_id)
    try:
        own_sections.remove_layout(cfg, lib, type, layout)
    except FileNotFoundError as exc:
        raise HTTPException(404, "Only layouts made with the builder can be removed here.") from exc
    return Response(status_code=204)


# --------------------------------------------------------------------------- elements


class ElementBody(BaseModel):
    name: str = Field(max_length=20)
    value: str | None = Field(default=None, max_length=120)
    literal: str | None = Field(default=None, max_length=40)
    values: dict[str, Any] = Field(default_factory=dict)


@router.post("/sites/{site_id}/builder/element")
def element(site_id: str, body: ElementBody, cfg: Cfg) -> dict[str, Any]:
    """An element drawn with sample content, for the builder's canvas."""
    sites.load_site(cfg, site_id)
    if body.name not in ph.ELEMENTS:
        raise HTTPException(422, f"{body.name} isn't an element.")
    if body.literal is not None and re.fullmatch(r"[a-z0-9-]{1,40}", body.literal):
        source = "{{> " + body.name + f" '{body.literal}'" + "}}"
    elif body.value and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", body.value):
        source = "{{> " + body.name + " " + body.value + "}}"
    else:
        source = "{{> " + body.name + "}}"
    return {"html": ph.render(source, body.values)}
