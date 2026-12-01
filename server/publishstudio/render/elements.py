"""Elements: small parts that are the same in every section (`{{> buttons buttons}}`, `{{> logo}}`…).

A section's HTML only places them; the app renders them, so they always follow the brand (button
style, logo for dark mode, the visitors' switch) and the safety rules, and a section never has to
write them itself.

    {{> buttons field}}   a row of buttons from a list field (label, link, style)
    {{> logo}}            the brand logo (switching for dark mode), or the site name
    {{> menu}}            the site menu's links, the current page marked
    {{> mode}}            the visitors' light/dark switch (when the brand shows it)
    {{> icon field}}      a built-in icon by name, or the field's own short text (a symbol)
    {{> icon 'check'}}    a built-in icon, named in the HTML

Icons are from Lucide (ISC licence, see ICONS-LICENSE.txt), drawn in the current text colour.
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
MENU = (
    '{{#each nav}}<a class="nav__link{{#if current}} is-current{{/if}}{{#if style}} nav__link--{{style}}{{/if}}" '
    'href="{{href}}"{{#if current}} aria-current="page"{{/if}}>{{label}}</a>{{/each}}'
)
MODE = (
    '{{#if brand.modeSwitch}}<button type="button" class="ps-mode" data-ps-mode hidden aria-label="Dark mode" '
    'aria-pressed="false">☾</button>{{/if}}'
)


@cache
def icons() -> dict[str, str]:
    """The built-in icons: name → the SVG's shapes."""
    data = json.loads(resources.files(__package__).joinpath("icons.json").read_text(encoding="utf-8"))
    return dict(data["icons"])


def icon_svg(name: str) -> str:
    return (
        '<svg class="ps-icon" viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">'
        f"{icons()[name]}</svg>"
    )


def icon(value: Any) -> str:
    """A built-in icon by name; anything else is shown as short text (a symbol like ◎ or 3)."""
    if not isinstance(value, str) or not value.strip():
        return ""
    name = value.strip()
    if name in icons():
        return Markup(icon_svg(name))
    return html.escape(name[:4])


register_element("buttons", BUTTONS)
register_element("logo", LOGO)
register_element("menu", MENU)
register_element("mode", MODE)
register_element("icon", icon)
