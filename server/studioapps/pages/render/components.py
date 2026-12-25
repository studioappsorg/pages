"""Components: the section types a page is built from, and their variations.

A component (a *section type*) is an id like `core/hero`, a version, a name and category for the
palette, its fields (the content every variation shares), and one or more **variations**: layouts
of the same content. Each variation has a name and may have its own HTML, its own CSS and extra
fields of its own; anything it doesn't have comes from the type. The first variation is the
default, and a section stores it as no variant at all, so sections from before 0.12 keep theirs.

The built-in library is read from `core-sections/`, a folder per type:

    hero/type.json                  id, version, name, category, icon, fields, variations (in order)
    hero/section.html, section.css  shared by the variations
    hero/section.js                 optional: the script of variations without their own
    hero/variations/<id>/variation.json   name, extra fields, which type fields it shows
    hero/variations/<id>/section.html     optional: its own layout
    hero/variations/<id>/section.css      optional: its own styles (written for the section, `&`)

Components that arrive with templates are JSON (the same keys, with `variations` as a list, or
the older `variants`, a list of names) and are stored in the site's database.

Each component's CSS is nested inside its own class (`.ps-c-core-hero { … }`) using native CSS
nesting, so it can only style its own sections; a variation's CSS is nested once more inside
`&.ps-v-<id> { … }`, so it only styles sections in that variation.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from .fields import FieldError, check_fields
from .placeholders import TemplateError, validate
from .scripts import LIBRARY_ID, ScriptLibrary

COMPONENT_ID = re.compile(r"^[a-z][a-z0-9-]{0,30}/[a-z][a-z0-9-]{0,40}$")
VERSION = re.compile(r"^\d+\.\d+\.\d+$")
VARIATION_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")


class ComponentError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Variation:
    id: str
    name: str
    html: str  # its own layout, or the type's
    css: str  # its own styles (as written, before nesting); "" when it has none
    fields: list[dict[str, Any]] = field(default_factory=list)  # extra fields of its own
    shows: list[str] | None = None  # the type's fields it uses (None: all of them)
    own_html: bool = False
    script: str = ""  # its section.js (the body of a function given `el` and `ps`)
    requires: tuple[str, ...] = ()  # known libraries it needs (see scripts.py)
    source: str = ""  # where it came from when not with its type: "pack:<pack id>"

    def summary(self, default: bool) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "default": default,
            "fields": self.fields,
            "shows": self.shows,
            "ownLayout": self.own_html,
            "script": bool(self.script),
            "requires": list(self.requires),
            "source": self.source,
        }


@dataclass(frozen=True, slots=True)
class Component:
    id: str
    version: str
    name: str
    category: str
    icon: str
    fields: list[dict[str, Any]]
    variations: tuple[Variation, ...]
    html: str
    css: str  # the type's CSS followed by each variation's, nested in `&.ps-v-<id> { … }`
    source: str  # core | template | custom
    placement: str = "main"  # header | main | footer: where on the page its sections go
    base_css: str = ""  # the type's own CSS (for exporting)

    @property
    def css_class(self) -> str:
        return "ps-c-" + self.id.replace("/", "-")

    @property
    def default(self) -> Variation:
        return self.variations[0]

    @property
    def variants(self) -> list[str]:
        """The variations a section can store (all but the default, which is stored as none)."""
        return [v.id for v in self.variations[1:]]

    def variation(self, variant: str | None) -> Variation:
        """A section's variation: the one it names, or the default."""
        return next((v for v in self.variations[1:] if v.id == variant), self.variations[0])

    def stored_variant(self, variant: str | None) -> str | None:
        """What a section stores for `variant` (None for the default). KeyError if there's no such."""
        if variant in (None, "", self.default.id):
            return None
        if variant not in self.variants:
            raise KeyError(variant)
        return variant

    def fields_for(self, variant: str | None) -> list[dict[str, Any]]:
        """The fields a section in this variation has: the type's, then the variation's own."""
        return [*self.fields, *self.variation(variant).fields]

    def with_variations(self, extra: Iterable[Variation]) -> Component:
        """This type with more variations (from packs) after its own."""
        variations = (*self.variations, *extra)
        return replace(self, variations=variations, css=combined_css(self.base_css, variations))

    @property
    def needs(self) -> list[str]:
        """The Studio apps a site has to be connected to for this to show anything."""
        found = {str(f["app"]) for f in self.fields if f["type"] == "studioRef"}
        return sorted(found | ({"shop"} if any(f["type"] == "products" for f in self.fields) else set()))

    def summary(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "version": self.version,
            "name": self.name,
            "category": self.category,
            "icon": self.icon,
            "fields": self.fields,
            "variants": self.variants,
            "variations": [v.summary(i == 0) for i, v in enumerate(self.variations)],
            "source": self.source,
            "placement": self.placement,
        }


def _check_css(cid: str, css: Any, where: str) -> str:
    if not isinstance(css, str):
        raise ComponentError(f"{cid}: {where} css must be text")
    if "</style" in css.lower():
        raise ComponentError(f"{cid}: {where} css can't close the style element")
    return css


def _check_html(cid: str, html: Any, where: str) -> str:
    if not isinstance(html, str) or not html.strip():
        raise ComponentError(f"{cid}: {where} html is missing")
    try:
        validate(html)
    except TemplateError as exc:
        raise ComponentError(f"{cid}: {where}: {exc}") from exc
    return html


def _variations(cid: str, data: Mapping[str, Any], fields: list[dict[str, Any]], html: str) -> list[Variation]:
    raw = data.get("variations")
    if raw is None:
        # Before 0.12: `variants` is a list of names that share the HTML (their CSS is in the type's).
        names = data.get("variants", [])
        if not isinstance(names, list) or not all(isinstance(v, str) and VARIATION_ID.match(v) for v in names):
            raise ComponentError(f"{cid}: variants must be short lowercase names")
        raw = [{"id": "standard", "name": "Standard"}, *({"id": v} for v in names)]
    if not isinstance(raw, list) or not raw or len(raw) > 24:
        raise ComponentError(f"{cid}: variations must be a list of 1 to 24")
    keys = {f["key"] for f in fields}
    out: list[Variation] = []
    for item in raw:
        if not isinstance(item, Mapping):
            raise ComponentError(f"{cid}: each variation must be an object")
        vid = item.get("id")
        if not isinstance(vid, str) or not VARIATION_ID.match(vid) or any(v.id == vid for v in out):
            raise ComponentError(f"{cid}: variation id {vid!r} should be a short lowercase name, used once")
        extra = item.get("fields", [])
        try:
            check_fields([*fields, *extra] if isinstance(extra, list) else extra, f"{cid}.{vid}.fields")
        except FieldError as exc:
            raise ComponentError(str(exc)) from exc
        shows = item.get("shows")
        if shows is not None and (not isinstance(shows, list) or not set(shows) <= keys):
            raise ComponentError(f"{cid}.{vid}: shows must list fields of the section type")
        own = item.get("html")
        requires = item.get("requires", [])
        if not isinstance(requires, list) or not all(isinstance(r, str) and LIBRARY_ID.match(r) for r in requires):
            raise ComponentError(f"{cid}.{vid}: requires must list libraries by name, like ['swiper']")
        script = item.get("script", "")
        if not isinstance(script, str) or "</script" in script.lower():
            raise ComponentError(f"{cid}.{vid}: script must be text")
        out.append(
            Variation(
                id=vid,
                name=str(item.get("name") or vid.replace("-", " ").capitalize())[:60],
                html=_check_html(cid, own, vid) if own is not None else html,
                css=_check_css(cid, item.get("css", ""), vid),
                fields=list(extra),
                shows=list(shows) if shows is not None else None,
                own_html=own is not None,
                script=script,
                requires=tuple(requires),
            )
        )
    return out


def parse_component(data: Any, source: str) -> Component:
    if not isinstance(data, Mapping):
        raise ComponentError("A component must be a JSON object")
    cid = data.get("id")
    if not isinstance(cid, str) or not COMPONENT_ID.match(cid):
        raise ComponentError(f"Component id {cid!r} should look like 'core/hero'")
    version = str(data.get("version", ""))
    if not VERSION.match(version):
        raise ComponentError(f"{cid}: version {version!r} should look like 1.0.0")
    fields = data.get("fields", [])
    try:
        check_fields(fields, f"{cid}.fields")
    except FieldError as exc:
        raise ComponentError(str(exc)) from exc
    html = _check_html(cid, data.get("html", ""), "the type's")
    css = _check_css(cid, data.get("css", ""), "the type's")
    placement = data.get("placement", "main")
    if placement not in ("header", "main", "footer"):
        raise ComponentError(f"{cid}: placement must be header, main or footer")
    variations = _variations(cid, data, list(fields), html)
    return Component(
        id=cid,
        version=version,
        name=str(data.get("name") or cid),
        category=str(data.get("category") or "Content"),
        icon=str(data.get("icon") or "square"),
        fields=list(fields),
        variations=tuple(variations),
        html=html,
        css=combined_css(css, variations),
        source=source,
        placement=placement,
        base_css=css,
    )


def combined_css(base: str, variations: Iterable[Variation]) -> str:
    """The type's CSS, then each variation's nested in `&.ps-v-<id> { … }`."""
    return base.rstrip() + "".join(f"\n&.ps-v-{v.id} {{\n{v.css.strip()}\n}}" for v in variations if v.css.strip())


def component_json(c: Component) -> dict[str, Any]:
    """A component as JSON (for templates), in the 0.12 form with `variations`."""
    out: dict[str, Any] = {
        "id": c.id, "version": c.version, "name": c.name, "category": c.category, "icon": c.icon,
        "fields": c.fields, "placement": c.placement, "html": c.html, "css": c.base_css,
    }  # fmt: skip
    out["variations"] = []
    for v in c.variations:
        item: dict[str, Any] = {"id": v.id, "name": v.name}
        if v.own_html:
            item["html"] = v.html
        if v.css:
            item["css"] = v.css
        if v.fields:
            item["fields"] = v.fields
        if v.shows is not None:
            item["shows"] = v.shows
        if v.script:
            item["script"] = v.script
        if v.requires:
            item["requires"] = list(v.requires)
        out["variations"].append(item)
    return out


def read_type_folder(folder: Path) -> dict[str, Any]:
    """A section type's folder (see the module docstring) as the JSON a component is parsed from."""

    def text(path: Path) -> str | None:
        return path.read_text(encoding="utf-8") if path.is_file() else None

    data = json.loads((folder / "type.json").read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ComponentError(f"{folder.name}/type.json must be a JSON object")
    data["html"] = text(folder / "section.html") or ""
    data["css"] = text(folder / "section.css") or ""
    order = data.get("variations")
    if order is None and "extends" in data and (folder / "variations").is_dir():
        # More layouts for an existing type (packs): every variations/ folder, in name order.
        order = sorted(p.name for p in (folder / "variations").iterdir() if p.is_dir())
    if not isinstance(order, list) or not order:
        raise ComponentError(f"{folder.name}/type.json: list its variations, default first")
    variations = []
    for vid in order:
        vf = folder / "variations" / str(vid)
        if not (vf / "variation.json").is_file():
            raise ComponentError(f"{folder.name}: variations/{vid}/variation.json is missing")
        item = json.loads((vf / "variation.json").read_text(encoding="utf-8"))
        if not isinstance(item, dict):
            raise ComponentError(f"{folder.name}/variations/{vid}/variation.json must be a JSON object")
        item["id"] = vid
        if (own := text(vf / "section.html")) is not None:
            item["html"] = own
        if (own_css := text(vf / "section.css")) is not None:
            item["css"] = own_css
        if (own_js := text(vf / "section.js") or text(folder / "section.js")) is not None:
            item["script"] = own_js
        variations.append(item)
    data["variations"] = variations
    return data


class Library:
    """The components a site can use: the core library plus any of the site's own, and the known
    script libraries their variations may require."""

    def __init__(
        self, components: Iterable[Component] = (), libraries: Mapping[str, ScriptLibrary] | None = None
    ) -> None:
        self._by_id: dict[str, Component] = {}
        self.libraries: dict[str, ScriptLibrary] = dict(libraries or {})
        self.packs: dict[str, Any] = {}  # installed section packs (packs.Pack), by id
        for c in components:
            self.add(c)

    def add(self, component: Component) -> None:
        self._by_id[component.id] = component

    def get(self, cid: str) -> Component | None:
        return self._by_id.get(cid)

    def all(self) -> list[Component]:
        return sorted(self._by_id.values(), key=lambda c: (c.category, c.name))

    def with_extra(self, extra: Iterable[Component]) -> Library:
        lib = Library(self._by_id.values(), self.libraries)
        lib.packs = self.packs
        for c in extra:
            lib.add(c)
        return lib

    def with_packs(self, packs: Iterable[Any]) -> Library:
        """This library with section packs added: their new types, and their variations of
        existing types (after the type's own)."""
        lib = self.with_extra(())
        for pack in packs:
            for c in pack.types:
                if c.id not in lib._by_id:
                    lib.add(c)
            for type_id, variations in pack.additions.items():
                base = lib.get(type_id)
                if base is not None:
                    taken = {v.id for v in base.variations}
                    lib.add(base.with_variations(v for v in variations if v.id not in taken))
        return lib


def load_core(folder: Path, libraries: Mapping[str, ScriptLibrary] | None = None) -> Library:
    """Read the built-in library: a folder per section type. A broken one stops start-up with a
    clear message, since the library ships with the app and should never be wrong."""
    known = dict(libraries or {})
    components = []
    for path in sorted(p for p in folder.iterdir() if (p / "type.json").is_file()):
        try:
            component = parse_component(read_type_folder(path), "core")
        except (ComponentError, json.JSONDecodeError, OSError) as exc:
            raise ComponentError(f"{path.name}: {exc}") from exc
        for v in component.variations:
            if known and (missing := [r for r in v.requires if r not in known]):
                raise ComponentError(f"{path.name}: {v.id} requires unknown libraries: {', '.join(missing)}")
        components.append(component)
    return Library(components, known)


# --------------------------------------------------------------------------- sample content

_SAMPLE_TEXT = "A sentence or two here shows how this layout handles text."


def sample_values(component: Component, image: str = "") -> dict[str, Any]:
    """Content for showing a section type's layouts before anything is filled in: the fields'
    defaults, then short stand-ins (an image from the site when there is one)."""

    def one(f: Mapping[str, Any], depth: int = 0) -> Any:
        if "default" in f:
            return f["default"]
        kind = f["type"]
        if kind == "text":
            return _SAMPLE_TEXT if f.get("multiline") else str(f.get("label") or "Sample")
        if kind in ("markdown", "richtext"):
            return _SAMPLE_TEXT
        if kind == "image":
            return image
        if kind == "link":
            return "#"
        if kind == "select":
            return f["options"][0] if f.get("options") else ""
        if kind == "list" and depth == 0:
            sub = list(f.get("fields") or [])
            items = []
            for i in range(2 if any(x.get("key") == "style" for x in sub) else 3):
                item = {x["key"]: one(x, 1) for x in sub}
                if "style" in item and i == 1:
                    item["style"] = "secondary"
                for key, label in (("label", ("Get started", "Learn more", "More")[i]), ("title", f"Point {i + 1}")):
                    if key in item and not any(x["key"] == key and "default" in x for x in sub):
                        item[key] = label
                items.append(item)
            return items
        return None

    out: dict[str, Any] = {}
    for f in component.fields:
        value = one(f)
        if value is not None:
            out[f["key"]] = value
    return out


def variation_defaults(component: Component, variant: str | None, values: Mapping[str, Any]) -> dict[str, Any]:
    """`values` with the defaults of the variation's own fields added where they're missing (when a
    section switches to a variation with extra fields)."""
    return {**{f["key"]: f["default"] for f in component.variation(variant).fields if "default" in f}, **values}


def core_library(components_dir: Path, libraries_dir: Path) -> Library:
    """The built-in section types with the known script libraries."""
    from .scripts import load_libraries

    return load_core(components_dir, load_libraries(libraries_dir))
