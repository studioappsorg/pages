"""Components: the section types a page is built from.

A component is one JSON file: an id like `core/hero`, a version, a name and category for the
palette, its fields, and its HTML (with placeholders) and CSS. The built-in library is read from
`core-components/`; components that arrive with templates are stored in the site's database.

Each component's CSS is nested inside its own class (`.ps-c-core-hero { … }`) using native CSS
nesting, so it can only style its own sections.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .fields import FieldError, check_fields
from .placeholders import TemplateError, validate

COMPONENT_ID = re.compile(r"^[a-z][a-z0-9-]{0,30}/[a-z][a-z0-9-]{0,40}$")
VERSION = re.compile(r"^\d+\.\d+\.\d+$")


class ComponentError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Component:
    id: str
    version: str
    name: str
    category: str
    icon: str
    fields: list[dict[str, Any]]
    variants: list[str]
    html: str
    css: str
    source: str  # core | template | custom
    placement: str = "main"  # header | main | footer: where on the page its sections go

    @property
    def css_class(self) -> str:
        return "ps-c-" + self.id.replace("/", "-")

    def summary(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "version": self.version,
            "name": self.name,
            "category": self.category,
            "icon": self.icon,
            "fields": self.fields,
            "variants": self.variants,
            "source": self.source,
            "placement": self.placement,
        }


def parse_component(data: Any, source: str) -> Component:
    if not isinstance(data, Mapping):
        raise ComponentError("A component must be a JSON object")
    cid = data.get("id")
    if not isinstance(cid, str) or not COMPONENT_ID.match(cid):
        raise ComponentError(f"Component id {cid!r} should look like 'core/hero'")
    version = str(data.get("version", ""))
    if not VERSION.match(version):
        raise ComponentError(f"{cid}: version {version!r} should look like 1.0.0")
    try:
        check_fields(data.get("fields", []), f"{cid}.fields")
    except FieldError as exc:
        raise ComponentError(str(exc)) from exc
    html, css = data.get("html", ""), data.get("css", "")
    if not isinstance(html, str) or not html.strip():
        raise ComponentError(f"{cid}: html is missing")
    if not isinstance(css, str):
        raise ComponentError(f"{cid}: css must be text")
    if "</style" in css.lower():
        raise ComponentError(f"{cid}: css can't close the style element")
    try:
        validate(html)
    except TemplateError as exc:
        raise ComponentError(f"{cid}: {exc}") from exc
    variants = data.get("variants", [])
    if not isinstance(variants, list) or not all(
        isinstance(v, str) and re.fullmatch(r"[a-z0-9-]+", v) for v in variants
    ):
        raise ComponentError(f"{cid}: variants must be short lowercase names")
    placement = data.get("placement", "main")
    if placement not in ("header", "main", "footer"):
        raise ComponentError(f"{cid}: placement must be header, main or footer")
    return Component(
        id=cid,
        version=version,
        name=str(data.get("name") or cid),
        category=str(data.get("category") or "Content"),
        icon=str(data.get("icon") or "square"),
        fields=list(data.get("fields", [])),
        variants=list(variants),
        html=html,
        css=css,
        source=source,
        placement=placement,
    )


class Library:
    """The components a site can use: the core library plus any of the site's own."""

    def __init__(self, components: Iterable[Component] = ()) -> None:
        self._by_id: dict[str, Component] = {}
        for c in components:
            self.add(c)

    def add(self, component: Component) -> None:
        self._by_id[component.id] = component

    def get(self, cid: str) -> Component | None:
        return self._by_id.get(cid)

    def all(self) -> list[Component]:
        return sorted(self._by_id.values(), key=lambda c: (c.category, c.name))

    def with_extra(self, extra: Iterable[Component]) -> Library:
        lib = Library(self._by_id.values())
        for c in extra:
            lib.add(c)
        return lib


def load_core(folder: Path) -> Library:
    """Read the built-in library. A broken file stops start-up with a clear message, since the
    library ships with the app and should never be wrong."""
    components = []
    for path in sorted(folder.glob("*.json")):
        try:
            components.append(parse_component(json.loads(path.read_text(encoding="utf-8")), "core"))
        except (ComponentError, json.JSONDecodeError) as exc:
            raise ComponentError(f"{path.name}: {exc}") from exc
    return Library(components)
