"""Pages designed visually, in the GrapesJS editor (0.10).

A visual page is a GrapesJS design: free HTML and CSS the owner edits on the canvas, with
**live blocks** in among it. A live block is a section whose content comes from the site rather
than from what's typed on the page: the menu, the footer, lists of blog posts and downloads, the
article on an item page, and Forms and Campaign forms. On the canvas it's a placeholder,

    <div data-ps-live="core/collection-list" data-ps-values="{…}" data-ps-variant="grid"></div>

drawn by the server, with its fields edited in the usual field panel.

What's stored (pages.design, JSON):

- `project`: GrapesJS's own project data, so the editor opens the page as it was left;
- `html` and `css`: what the editor produced, **cleaned on save**: only the elements and attributes
  sections may use (no scripts, no event handlers, no frames, no inline styles), and CSS rules
  scoped to the page's content (`.ps-design …`), with url() only to the site's own media/ and assets/.

Addresses are stored relative ("media/med_….webp"); the editor gets them as preview addresses
and gives them back that way, so nothing depends on where the app is served.

`to_sections` turns the stored design into the list the renderer already draws: live blocks become
ordinary sections, and the HTML between them becomes `ps/html` pieces. So preview, publishing,
domains and everything else work the same for both kinds of page.
"""

from __future__ import annotations

import html as htmllib
import json
import re
from typing import Any

import nh3
import tinycss2  # type: ignore[import-untyped]

from .editing import Conflict
from .render.components import Component, Library
from .render.page import CSS_PIECE, HTML_PIECE, SectionData
from .render.safety import _PREFIXES, _SCHEMES, ALLOWED_TAGS, GENERIC_ATTRS, TAG_ATTRS

MAX_DESIGN = 3 * 1024 * 1024

_TAGS = ALLOWED_TAGS | {"button"}
_ATTRS = {tag: GENERIC_ATTRS | {"tabindex"} | extra for tag, extra in {**TAG_ATTRS, "button": {"type"}}.items()}
_ATTRS["*"] = GENERIC_ATTRS | {"tabindex"}

_LIVE = re.compile(r"<div\b([^>]*\bdata-ps-live=\"[^\"]*\"[^>]*)>\s*</div>")
_ATTR = re.compile(r'([a-zA-Z_:][-a-zA-Z0-9_:.]*)="([^"]*)"')
_COMPONENT_ID = re.compile(r"^[a-z0-9][a-z0-9-]*/[a-z0-9][a-z0-9-]*$")
_LOCAL = re.compile(r"^(?:media|assets)/[A-Za-z0-9][A-Za-z0-9._/-]{0,200}$")


def is_live(component: Component) -> bool:
    """Sections that draw from the site, not from what's typed: they stay live on a visual page."""
    kinds = {f["type"] for f in component.fields}
    return (
        component.placement in ("header", "footer")
        or bool(kinds & {"collection", "studioRef", "products"})
        or component.id in ("core/article",)
    )


# --------------------------------------------------------------------------- addresses


def localise(text: str, prefix: str) -> str:
    """Preview addresses ("/site/<id>/media/x.webp") back to stored ones ("media/x.webp")."""
    return text.replace(prefix, "") if prefix else text


_JSON_REF = re.compile(r'(?<=")(?=(?:media|assets)/)')
_JSON_URL = re.compile(r"url\((\\?[\"']?)(?=(?:media|assets)/)")


def absolutise_project(text: str, prefix: str) -> str:
    """Stored addresses in a project's JSON to preview addresses, for the canvas."""
    text = _JSON_REF.sub(prefix, text)
    return _JSON_URL.sub(lambda m: f"url({m.group(1)}{prefix}", text)


# --------------------------------------------------------------------------- cleaning


def clean_html(markup: str) -> str:
    return str(
        nh3.clean(
            markup,
            tags=_TAGS,
            attributes=_ATTRS,
            generic_attribute_prefixes=set(_PREFIXES),
            url_schemes=_SCHEMES,
            link_rel=None,
            strip_comments=True,
        )
    )


_BAD_VALUE = re.compile(r"expression|javascript:|@import|behavior|-moz-binding|\\", re.IGNORECASE)
_BAD_SELECTOR = re.compile(r"(?:^|[\s,>+~])(?:html|body|:root|head)\b", re.IGNORECASE)
_PROPERTY = re.compile(r"^-?[a-z][a-z0-9-]*$")


def _clean_declarations(tokens: list[Any]) -> str:
    out = []
    for decl in tinycss2.parse_blocks_contents(tokens, skip_comments=True, skip_whitespace=True):
        if decl.type != "declaration" or not _PROPERTY.match(decl.lower_name):
            continue
        value = tinycss2.serialize(decl.value).strip()
        if not value or _BAD_VALUE.search(value):
            continue
        bad_url = False
        for token in decl.value:
            if token.type == "url" and not _LOCAL.match(token.value):
                bad_url = True
            elif token.type == "function" and token.lower_name == "url":
                arg = next((t for t in token.arguments if t.type == "string"), None)
                if arg is None or not _LOCAL.match(arg.value):
                    bad_url = True
        if bad_url:
            continue
        out.append(f"{decl.lower_name}: {value}{' !important' if decl.important else ''}")
    return "; ".join(out)


def _scope(prelude: str) -> str | None:
    parts = []
    for selector in prelude.split(","):
        selector = selector.strip()
        if not selector or _BAD_SELECTOR.search(selector) or "{" in selector or "}" in selector:
            return None
        if selector == "*" or selector.startswith("*"):
            return None
        parts.append(f".ps-design {selector}")
    return ", ".join(parts)


def _clean_rules(rules: list[Any], depth: int = 0) -> list[str]:
    out: list[str] = []
    for rule in rules:
        if rule.type == "qualified-rule":
            selector = _scope(tinycss2.serialize(rule.prelude))
            body = _clean_declarations(rule.content)
            if selector and body:
                out.append(f"{selector} {{ {body} }}")
        elif rule.type == "at-rule" and rule.lower_at_keyword == "media" and depth == 0 and rule.content:
            condition = tinycss2.serialize(rule.prelude).strip()
            if _BAD_VALUE.search(condition) or "{" in condition:
                continue
            inner = _clean_rules(tinycss2.parse_rule_list(rule.content, skip_comments=True, skip_whitespace=True), 1)
            if inner:
                out.append(f"@media {condition} {{\n" + "\n".join(inner) + "\n}")
    return out


def clean_css(css: str) -> str:
    """Only plain rules and @media, scoped to the page's content, with safe values."""
    rules = tinycss2.parse_stylesheet(css, skip_comments=True, skip_whitespace=True)
    return "\n".join(_clean_rules(rules))


def clean_design(project: Any, markup: str, css: str, prefix: str) -> dict[str, Any]:
    """What the editor sent, ready to store."""
    if not isinstance(project, dict):
        raise Conflict("The design couldn't be read.")
    project_text = localise(json.dumps(project, ensure_ascii=False), prefix)
    if len(project_text) + len(markup) + len(css) > MAX_DESIGN:
        raise Conflict("This page's design is too large. Split it into more pages.")
    return {
        "project": json.loads(project_text),
        "html": clean_html(localise(markup, prefix)),
        "css": clean_css(localise(css, prefix)),
    }


# --------------------------------------------------------------------------- live blocks


def live_placeholder(component_id: str, values: dict[str, Any], variant: str | None) -> str:
    attrs = f'data-ps-live="{htmllib.escape(component_id)}" data-ps-values="{htmllib.escape(json.dumps(values))}"'
    if variant:
        attrs += f' data-ps-variant="{htmllib.escape(variant)}"'
    return f"<div {attrs}></div>"


def live_component(tag: str) -> str:
    """The section type a live block's tag stands for."""
    return htmllib.unescape(dict(_ATTR.findall(tag)).get("data-ps-live", ""))


def _live_section(attrs_text: str, n: int) -> SectionData | None:
    attrs = {k: htmllib.unescape(v) for k, v in _ATTR.findall(attrs_text)}
    component_id = attrs.get("data-ps-live", "")
    if not _COMPONENT_ID.match(component_id):
        return None
    try:
        values = json.loads(attrs.get("data-ps-values") or "{}")
    except ValueError:
        values = {}
    return SectionData(
        id=f"live{n}",
        component_id=component_id,
        values=values if isinstance(values, dict) else {},
        variant=attrs.get("data-ps-variant") or None,
    )


def to_sections(design: dict[str, Any]) -> list[SectionData]:
    """A stored design as the renderer's list: its CSS, then HTML pieces and live sections in order."""
    markup = str(design.get("html") or "")
    out = [SectionData("design-css", CSS_PIECE, {"css": str(design.get("css") or "")})]
    at = 0
    for n, match in enumerate(_LIVE.finditer(markup)):
        piece = markup[at : match.start()]
        if piece.strip():
            out.append(SectionData(f"html{n}", HTML_PIECE, {"html": piece}))
        live = _live_section(match.group(1), n)
        if live is not None:
            out.append(live)
        at = match.end()
    rest = markup[at:]
    if rest.strip():
        out.append(SectionData("html-end", HTML_PIECE, {"html": rest}))
    return out


def seed(sections: list[SectionData], library: Library, render_static: Any) -> str:
    """A sections page as a starting design: live sections as placeholders, the rest as their HTML
    (drawn with preview addresses, as the canvas needs). `render_static(section)` draws one."""
    parts = []
    for section in sections:
        component = library.get(section.component_id)
        if component is None:
            continue
        if is_live(component):
            parts.append(live_placeholder(component.id, section.values, section.variant))
        else:
            parts.append(render_static(section))
    return "\n".join(parts)
