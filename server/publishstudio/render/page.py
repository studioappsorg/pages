"""A whole page: theme, sections and site-wide values rendered into one HTML document.

The same function serves the editor's preview and (from 0.6) the static publish, so what you see
while editing is exactly what visitors get.
"""

from __future__ import annotations

import html
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from importlib import resources
from typing import Any

from .components import Component, Library
from .fields import prepare, safe_url
from .placeholders import render
from .theme import theme_css

_BASE_CSS = resources.files("publishstudio.render").joinpath("base.css").read_text(encoding="utf-8")

_MISSING = (
    '<div class="ps-missing" role="note" style="padding:1rem;margin:1rem;border:1px dashed currentColor;'
    "border-radius:8px;font:14px system-ui\">This section uses {name}, which isn't installed.</div>"
)


@dataclass(slots=True)
class PageData:
    id: str
    slug: str
    title: str
    seo: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class SectionData:
    id: str
    component_id: str
    values: dict[str, Any] = field(default_factory=dict)
    variant: str | None = None


@dataclass(slots=True)
class SiteData:
    name: str
    theme: dict[str, Any]
    globals: dict[str, Any]
    pages: list[PageData]
    lang: str = "en"


def url_resolver(base: str) -> Any:
    """Point site addresses at `base` (the preview's /site prefix; empty when published)."""
    base = base.rstrip("/")

    def resolve(url: str) -> str:
        if url.startswith("/") and not url.startswith("//"):
            return base + url if base else url
        if ":" in url.split("/")[0] or url.startswith(("#", "?", "//")):
            return url
        return f"{base}/{url}"

    return resolve


def _nav(site: SiteData, current: PageData, resolve: Any) -> list[dict[str, Any]]:
    pages = {p.id: p for p in site.pages}
    items = []
    for entry in site.globals.get("nav") or []:
        if not isinstance(entry, Mapping):
            continue
        label = str(entry.get("label") or "")
        page = pages.get(str(entry.get("page") or ""))
        if page:
            href, is_current = resolve(page.slug), page.id == current.id
        else:
            link = safe_url(entry.get("link"))
            if not link:
                continue
            href, is_current = resolve(link), False
        items.append({"label": label, "href": href, "current": is_current, "style": str(entry.get("style") or "")})
    return items


def render_section(component: Component, section: SectionData, shared: Mapping[str, Any], resolve: Any) -> str:
    values = prepare(component.fields, section.values, resolve)
    variant = section.variant if section.variant in component.variants else None
    inner = render(component.html, {**shared, **values})
    classes = f"ps-section {component.css_class}" + (f" ps-v-{variant}" if variant else "")
    sid = html.escape(section.id)
    return f'<div class="{classes}" id="s-{sid}" data-ps-section="{sid}">{inner}</div>'


def render_page(
    site: SiteData,
    page: PageData,
    sections: list[SectionData],
    library: Library,
    *,
    base: str = "",
) -> str:
    resolve = url_resolver(base)
    nav = _nav(site, page, resolve)
    shared = {
        "globals": site.globals,
        "site": {"name": site.name},
        "page": {"title": page.title, "slug": page.slug},
        "nav": nav,
        "home": resolve("/"),
        "year": datetime.now(UTC).year,
    }
    header: list[str] = []
    main: list[str] = []
    footer: list[str] = []
    used: dict[str, Component] = {}
    for section in sections:
        component = library.get(section.component_id)
        if component is None:
            main.append(_MISSING.format(name=html.escape(section.component_id)))
            continue
        used[component.id] = component
        target = {"header": header, "footer": footer}.get(component.placement, main)
        target.append(render_section(component, section, shared, resolve))

    component_css = "\n".join(f".{c.css_class} {{\n{c.css}\n}}" for c in used.values() if c.css.strip())
    description = str(page.seo.get("description") or site.globals.get("description") or "")
    title = page.title if page.slug == "/" and page.title == site.name else f"{page.title} · {site.name}"
    accent = str((site.theme.get("colors") or {}).get("light", {}).get("accent", "#A34D26"))
    head = [
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{html.escape(title)}</title>",
        f'<meta name="description" content="{html.escape(description)}">' if description else "",
        f'<meta name="theme-color" content="{html.escape(accent)}">',
        f'<meta property="og:title" content="{html.escape(page.title)}">',
        f"<style>\n{_BASE_CSS}\n{theme_css(site.theme)}\n{component_css}\n</style>",
    ]
    body = [
        '<a class="ps-skip" href="#main">Skip to content</a>',
        *header,
        '<main id="main">',
        *main,
        "</main>",
        *footer,
    ]
    return (
        f'<!doctype html>\n<html lang="{html.escape(site.lang)}">\n<head>\n'
        + "\n".join(h for h in head if h)
        + "\n</head>\n<body>\n"
        + "\n".join(body)
        + "\n</body>\n</html>\n"
    )
