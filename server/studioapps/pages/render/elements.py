"""Elements: small parts that are the same in every section (`{{> buttons buttons}}`, `{{> logo}}`…).

A section's HTML only places them; the app renders them, so they always follow the brand (button
style, logo for dark mode, the visitors' switch) and the safety rules, and a section never has to
write them itself.

    {{> buttons field}}   a row of buttons from a list field (label, link, style)
    {{> logo}}            the brand logo (switching for dark mode), or the site name
    {{> menu}}            the site menu's links and drop-downs, the current page marked (one button on a
                          phone), and the shop's cart when there's a shop
    {{> mode}}            the visitors' light/dark switch (when the brand shows it)
    {{> icon field}}      a built-in icon by name, or the field's own short text (a symbol)
    {{> icon 'check'}}    a built-in icon, named in the HTML

Icons are the whole Lucide set (ISC licence) and Font Awesome Free's brand icons ("brand-facebook";
icons CC BY 4.0, see ICONS-LICENSE.txt), drawn as plain SVG in the current text colour.
"""

from __future__ import annotations

import html
import json
from functools import cache
from importlib import resources
from typing import Any

from .placeholders import Markup, register_element

BUTTONS = (
    '{{#if this}}<div class="ps-buttons">{{#each this}}'
    '<a class="ps-btn ps-btn--{{style}}" href="{{link}}">{{label}}</a>{{/each}}</div>{{/if}}'
)
LOGO = (
    '{{#if brand.logo}}<img class="ps-logo{{#if brand.logoDark}} ps-logo--has-dark{{/if}}" src="{{brand.logo}}" '
    'alt="{{site.name}}" height="32">{{#if brand.logoDark}}<img class="ps-logo ps-logo--dark" src="{{brand.logoDark}}" '
    'alt="{{site.name}}" height="32">{{/if}}{{else}}{{site.name}}{{/if}}'
)
_LINKS = (
    '{{#each nav}}{{#if items}}<details class="ps-menu" name="menu"><summary class="nav__link{{#if current}} is-current{{/if}}'
    '{{#if style}} nav__link--{{style}}{{/if}}">{{label}}</summary><div class="ps-menu__links">{{#each items}}'
    '<a class="ps-menu__link" href="{{href}}"{{#if current}} aria-current="page"{{/if}}>{{label}}</a>{{/each}}</div></details>'
    '{{else}}<a class="nav__link{{#if current}} is-current{{/if}}{{#if style}} nav__link--{{style}}{{/if}}" '
    'href="{{href}}"{{#if current}} aria-current="page"{{/if}}>{{label}}</a>{{/if}}{{/each}}'
)
# On a phone, a menu with more than a couple of entries is behind one button.
_BURGER = (
    '<details class="ps-burger" name="menu"><summary class="nav__link"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" '
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>Menu</summary>'
    '<div class="ps-burger__links">{{#each nav}}{{#if items}}<p class="ps-burger__title">{{label}}</p>{{#each items}}'
    '<a class="ps-burger__link ps-burger__link--in" href="{{href}}"{{#if current}} aria-current="page"{{/if}}>{{label}}</a>{{/each}}'
    '{{else}}<a class="ps-burger__link" href="{{href}}"{{#if current}} aria-current="page"{{/if}}>{{label}}</a>{{/if}}{{/each}}</div></details>'
)
_CART = (
    '{{#if shopCart}}<a class="ps-cart" href="{{shopCart}}" data-ps-cart aria-label="Cart"><svg viewBox="0 0 24 24" width="20" height="20" '
    'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<circle cx="8" cy="21" r="1"/><circle cx="19" cy="21" r="1"/>'
    '<path d="M2 2h2l2.7 12.4a2 2 0 0 0 2 1.6h9.7a2 2 0 0 0 2-1.6L22 7H5.1"/></svg><span class="ps-cart__count" hidden></span></a>{{/if}}'
)
MENU = (
    "{{#if navLong}}"
    + _BURGER
    + '<span class="ps-menu-wide">'
    + _LINKS
    + "</span>{{else}}"
    + _LINKS
    + "{{/if}}"
    + _CART
)
MODE = (
    '{{#if brand.modeSwitch}}<button type="button" class="ps-mode" data-ps-mode hidden aria-label="Dark mode" '
    'aria-pressed="false">☾</button>{{/if}}'
)


def _load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(resources.files(__package__).joinpath(name).read_text(encoding="utf-8"))
    return data


@cache
def icon_data() -> dict[str, Any]:
    """Both sets as stored: Lucide's {icons, tags} and the brands' {icons, labels, tags, credit}."""
    return {"lucide": _load("icons.json"), "brands": _load("brand-icons.json")}


@cache
def icons() -> dict[str, str]:
    """Every built-in icon's name → its SVG (Lucide's line icons, then the brand logos)."""
    lucide = icon_data()["lucide"]["icons"]
    return {name: icon_svg(name) for name in [*lucide, *icon_data()["brands"]["icons"]]}


def icon_svg(name: str) -> str:
    brand = icon_data()["brands"]["icons"].get(name)
    if brand is not None:
        # Font Awesome's licence asks for its credit alongside its icons.
        return (
            f'<svg class="ps-icon ps-icon--brand" viewBox="{brand["viewBox"]}" width="24" height="24" '
            'fill="currentColor" aria-hidden="true" focusable="false">'
            f"<!-- Font Awesome Free, CC BY 4.0: fontawesome.com/license/free -->{brand['shapes']}</svg>"
        )
    return (
        '<svg class="ps-icon" viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
        f"{icon_data()['lucide']['icons'][name]}</svg>"
    )


def icon(value: Any) -> str:
    """A built-in icon by name; anything else is shown as short text (a symbol like ◎ or 3)."""
    if not isinstance(value, str) or not value.strip():
        return ""
    name = value.strip()
    if name in icons():
        return Markup(icons()[name])
    return html.escape(name[:4])


def page_numbers(page: int, pages: int) -> list[int]:
    """The page links to show: the first, the last and the ones around the current page; 0 marks a
    gap ("…"). The browser's paging script (posts.js) makes the same list."""
    keep = sorted({1, pages, page - 1, page, page + 1} & set(range(1, pages + 1)))
    out: list[int] = []
    for n in keep:
        if out and n - out[-1] == 2:
            out.append(n - 1)  # a gap of one page shows the page itself
        elif out and n - out[-1] > 2:
            out.append(0)
        out.append(n)
    return out


def pager_links(page: int, pages: int, mode: str, param: str = "page") -> str:
    # The browser's script names the parameter after the list's heading (?all-posts=2) and redraws
    # these with it; without the script the first page is what's shown.
    """The links inside a pager: Previous, the page numbers (unless "prev-next"), Next."""

    def href(n: int) -> str:
        return "?" if n == 1 else f"?{param}={n}"

    def step(n: int, label: str, rel: str, ok: bool) -> str:
        if not ok:
            return f'<span class="ps-pager__step" aria-disabled="true">{label}</span>'
        return f'<a class="ps-pager__step" href="{href(n)}" data-page="{n}" rel="{rel}">{label}</a>'

    parts = [step(page - 1, "← Previous", "prev", page > 1)]
    if mode != "prev-next":
        for n in page_numbers(page, pages):
            if n == 0:
                parts.append('<span class="ps-pager__gap" aria-hidden="true">…</span>')
            elif n == page:
                parts.append(f'<span class="ps-pager__num" aria-current="page">{n}</span>')
            else:
                parts.append(f'<a class="ps-pager__num" href="{href(n)}" data-page="{n}" aria-label="Page {n}">{n}</a>')
    parts.append(step(page + 1, "Next →", "next", page < pages))
    return "".join(parts)


def pager(value: Any) -> str:
    """Page links for a list of posts: `{"mode": "numbers" | "prev-next", "pages": 4}` (the renderer
    makes the value). The first page is in the HTML; the browser draws the others (posts.js)."""
    if not isinstance(value, dict):
        return ""
    try:
        pages = int(value.get("pages") or 0)
    except (TypeError, ValueError):
        return ""
    mode = "prev-next" if value.get("mode") == "prev-next" else "numbers"
    if pages < 2:
        return ""
    label = str(value.get("label") or "").strip()
    name = html.escape(f"Pages of {label}" if label else "Pages", quote=True)
    return Markup(
        f'<nav class="ps-pager" aria-label="{name}" data-ps-pager><div class="ps-pager__links">'
        f"{pager_links(1, pages, mode)}</div>"
        '<p class="ps-visually-hidden" aria-live="polite" data-ps-status></p></nav>'
    )


register_element("buttons", BUTTONS)
register_element("logo", LOGO)
register_element("menu", MENU)
register_element("mode", MODE)
register_element("icon", icon)
register_element("pager", pager)
