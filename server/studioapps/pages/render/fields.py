"""Field types: checking a component's field schema, and turning stored values into values that
are safe to render.

Stored values are whatever the editor (or a template file) saved. Before rendering, each one is
run through its field type: defaults fill gaps, rich text and markdown are sanitised into
`Markup`, links and images lose anything that isn't a safe address, and unknown keys are dropped.
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import nh3
from markdown_it import MarkdownIt

from .placeholders import Markup

FIELD_TYPES = frozenset(
    {
        "text", "richtext", "markdown", "image", "gallery", "link", "select", "toggle",
        "number", "date", "color", "list", "collection", "studioRef", "file", "video", "tags", "icon", "api",
        "products",
    }
)  # fmt: skip

STUDIO_APPS = frozenset({"forms", "campaign"})
"""Apps a studioRef field can point into (BookingStudio joins when it has an embed)."""

KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")

API_KEYS = ("connection", "path", "query", "items", "title", "text", "link", "image", "meta")
"""An `api` field: the connection, the path and query to ask, where the list is in the answer, and
`{path}` templates for each item's title, text, link, image and small print."""

# Rich text keeps ordinary writing: paragraphs, emphasis, lists, links, headings, quotes, code.
_RICH_TAGS = {
    "p", "br", "strong", "b", "em", "i", "u", "s", "a", "ul", "ol", "li", "h2", "h3", "h4",
    "blockquote", "code", "pre", "hr", "img", "figure", "figcaption", "table", "thead", "tbody",
    "tr", "th", "td", "sup", "sub", "mark",
}  # fmt: skip
_RICH_ATTRS = {"a": {"href", "title"}, "img": {"src", "alt", "width", "height"}, "th": {"scope"}}
_SAFE_SCHEMES = {"http", "https", "mailto", "tel"}

_markdown = MarkdownIt("commonmark", {"html": False, "linkify": False, "typographer": True}).enable("table")


class FieldError(ValueError):
    pass


def check_fields(fields: Any, where: str = "fields") -> None:
    """Raise FieldError if a field schema is malformed (used when components are loaded)."""
    if not isinstance(fields, list):
        raise FieldError(f"{where} must be a list")
    seen: set[str] = set()
    for i, f in enumerate(fields):
        if not isinstance(f, Mapping):
            raise FieldError(f"{where}[{i}] must be an object")
        key, kind = f.get("key"), f.get("type")
        if not isinstance(key, str) or not KEY.match(key):
            raise FieldError(f"{where}[{i}] needs a key of letters, digits and _")
        if key in seen:
            raise FieldError(f"{where}: the key {key!r} is used twice")
        seen.add(key)
        if kind not in FIELD_TYPES:
            raise FieldError(f"{where}.{key}: unknown field type {kind!r}")
        if kind == "select" and not (isinstance(f.get("options"), list) and f["options"]):
            raise FieldError(f"{where}.{key}: a select needs options")
        if kind == "list":
            check_fields(f.get("fields"), f"{where}.{key}.fields")
        if kind == "studioRef" and f.get("app") not in STUDIO_APPS:
            raise FieldError(f"{where}.{key}: app must be one of {', '.join(sorted(STUDIO_APPS))}")


def safe_url(value: Any, *, allow_relative: bool = True) -> str:
    """The address if it's safe to put in href/src, otherwise an empty string."""
    if not isinstance(value, str):
        return ""
    url = value.strip()
    if not url or any(ord(c) < 32 for c in url):
        return ""
    scheme, sep, _ = url.partition(":")
    if sep and "/" not in scheme and "?" not in scheme and "#" not in scheme:
        return url if scheme.lower() in _SAFE_SCHEMES else ""  # javascript:, data:, … are dropped
    # No scheme: a relative address such as "/about", "#top" or "assets/hero.jpg".
    return url if allow_relative else ""


def sanitise_html(value: str) -> Markup:
    cleaned = nh3.clean(
        value,
        tags=_RICH_TAGS,
        attributes=_RICH_ATTRS,
        url_schemes=_SAFE_SCHEMES,
        link_rel="noopener",
    )
    return Markup(cleaned)


_STORED_REF = re.compile(r'(\s(?:src|href)=")((?:media|assets)/[^"]*)"')


def _stored_refs(markup: Markup, url: Callable[[str], str]) -> Markup:
    """Pictures and links in written text that point at the site's own files (media/…, as the
    writing editor stores them), pointed where the page is."""
    return Markup(_STORED_REF.sub(lambda m: f'{m.group(1)}{html.escape(url(html.unescape(m.group(2))))}"', markup))


_BREAK_LINE = re.compile(r"^[ \t>]*<br\s*/?>[ \t]*$", re.MULTILINE | re.IGNORECASE)
_BREAK = re.compile(r"<br\s*/?>", re.IGNORECASE)


def resolve_stored(markup: Markup, url: Callable[[str], str]) -> Markup:
    """The same, for writing that's already been drawn."""
    return _stored_refs(markup, url)


def render_markdown(value: str) -> Markup:
    # The writing editor keeps an empty line as <br />: a gap between paragraphs, or a line break
    # inside one. Raw HTML is never rendered, so these become Markdown's own.
    value = _BREAK.sub("\\\n", _BREAK_LINE.sub("", value))
    return sanitise_html(_markdown.render(value))


def tag_list(raw: Any) -> list[str]:
    """Tags from a list or a comma-separated string: trimmed, unique, at most 20."""
    items = raw if isinstance(raw, list) else str(raw or "").split(",")
    seen: dict[str, str] = {}
    for item in items:
        tag = re.sub(r"\s+", " ", str(item)).strip()[:40]
        if tag and tag.casefold() not in seen:
            seen[tag.casefold()] = tag
    return list(seen.values())[:20]


def _same(url: str) -> str:
    return url


def _one(field: Mapping[str, Any], raw: Any, url: Callable[[str], str]) -> Any:
    kind = field["type"]
    if raw is None:
        raw = field.get("default")
    if kind in ("text", "date", "collection"):
        return "" if raw is None else str(raw)
    if kind == "api":  # what to ask a connection, and how to show its answer (see page.api_items)
        raw = raw if isinstance(raw, Mapping) else {}
        out = {k: str(raw.get(k) or "")[:300] for k in API_KEYS}
        out["limit"] = (
            str(max(1, min(50, int(raw.get("limit") or 12)))) if str(raw.get("limit") or "12").isdigit() else "12"
        )
        return out
    if kind == "products":  # chosen in Shop, by id; the products themselves come in render_section
        return [str(x)[:60] for x in raw][:100] if isinstance(raw, list) else []
    if kind == "icon":  # a built-in icon's name, or a short symbol (the icon element decides)
        return "" if raw is None else str(raw).strip()[:40]
    if kind == "studioRef":
        # What was picked in the other app: {"id", "slug", "title"} for a form, {"id", "name"} for a
        # list. Turned into addresses when the page is rendered (render_section).
        if isinstance(raw, Mapping):
            return {k: str(raw[k])[:200] for k in ("id", "slug", "title", "name") if isinstance(raw.get(k), str)}
        return {"id": str(raw)[:200]} if raw else {}
    if kind == "richtext":
        return _stored_refs(sanitise_html(str(raw or "")), url)
    if kind == "markdown":
        return _stored_refs(render_markdown(str(raw or "")), url)
    if kind in ("image", "link", "file", "video"):
        safe = safe_url(raw)
        return url(safe) if safe else ""
    if kind == "tags":
        return [{"name": t} for t in tag_list(raw)]
    if kind == "gallery":
        safe_all = [safe_url(x) for x in raw] if isinstance(raw, list) else []
        return [url(u) for u in safe_all if u]
    if kind == "select":
        options = [str(o) for o in field["options"]]
        return str(raw) if str(raw) in options else options[0]
    if kind == "toggle":
        return bool(raw)
    if kind == "number":
        try:
            return float(raw) if "." in str(raw) else int(raw)
        except (TypeError, ValueError):
            return 0
    if kind == "color":
        name = str(raw or "")
        return f"var(--ps-{name})" if re.fullmatch(r"[a-z][a-z0-9-]{0,31}", name) else ""
    if kind == "list":
        items = raw if isinstance(raw, list) else []
        limit = field.get("max")
        if isinstance(limit, int):
            items = items[:limit]
        return [prepare(field["fields"], item if isinstance(item, Mapping) else {}, url) for item in items]
    raise FieldError(f"Unknown field type {kind!r}")  # check_fields stops this happening


def prepare(
    fields: Sequence[Mapping[str, Any]], values: Mapping[str, Any], url: Callable[[str], str] = _same
) -> dict[str, Any]:
    """Stored values → values ready for the placeholder renderer. `url` maps each safe link or
    image address to where it should point (the preview adds its base path)."""
    return {f["key"]: _one(f, values.get(f["key"]), url) for f in fields}
