"""Site-wide values ("globals"): the site's name and description, its navigation, and any values
the owner adds themselves (an app address, a phone number, a daily limit…), which every template
can show with {{globals.<key>}}.

The owner describes their own values with a small field list (the same field types components use,
minus lists), kept in the site's settings as `globals_schema`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from .editing import Conflict
from .render.fields import KEY, FieldError, check_fields, safe_url

RESERVED = {"siteName", "description", "nav"}
CUSTOM_TYPES = {"text", "markdown", "image", "link", "number", "toggle"}
MAX_CUSTOM = 40
MAX_MENU = 20


def normalise_schema(schema: Any) -> list[dict[str, Any]]:
    if not isinstance(schema, list) or len(schema) > MAX_CUSTOM:
        raise Conflict(f"Up to {MAX_CUSTOM} site values.")
    cleaned = []
    for item in schema:
        if not isinstance(item, Mapping):
            raise Conflict("Each site value needs a key, a type and a label.")
        key, kind = str(item.get("key", "")), item.get("type")
        if not KEY.match(key) or key in RESERVED:
            raise Conflict(f"{key or 'That key'} can't be used. Use letters and digits, like appUrl.")
        if kind not in CUSTOM_TYPES:
            raise Conflict(f"{key}: choose text, markdown, image, link, number or yes/no.")
        cleaned.append({"key": key, "type": kind, "label": str(item.get("label") or key)[:80],
                        "multiline": bool(item.get("multiline"))})  # fmt: skip
    try:
        check_fields(cleaned)
    except FieldError as exc:
        raise Conflict(str(exc)) from exc
    return cleaned


def _menu_item(entry: Any, page_ids: set[str], inside: bool = False) -> dict[str, Any] | None:
    """A link in the menu, or a drop-down: an entry with links under it (one level), which needs no
    page or address of its own."""
    label = str(entry.get("label") or "").strip()[:60] if isinstance(entry, Mapping) else ""
    if not label:
        return None
    item: dict[str, Any] = {"label": label}
    given = entry.get("items")
    under = [] if inside or not isinstance(given, list) else [i for x in given if (i := _menu_item(x, page_ids, True))]
    if len(under) > MAX_MENU:
        raise Conflict(f"Up to {MAX_MENU} links in a drop-down.")
    if page := str(entry.get("page") or ""):
        if page not in page_ids:
            raise Conflict(f"The menu item {label} points at a page that doesn't exist.")
        item["page"] = page
    elif link := safe_url(entry.get("link")):
        item["link"] = link
    elif not under:
        raise Conflict(f"The menu item {label} needs a page or a safe address.")
    if under:
        item["items"] = under
    return item


def keep_menu(nav: Any, keep: Callable[[Mapping[str, Any]], bool]) -> list[dict[str, Any]]:
    """The menu with only the links `keep` says yes to, drop-downs included. A drop-down whose own
    page goes stays for the links under it."""
    out = []
    for entry in nav if isinstance(nav, list) else []:
        if not isinstance(entry, Mapping):
            continue
        under = keep_menu(entry.get("items"), keep)
        rest = {k: v for k, v in entry.items() if k != "items"}
        if not keep(entry):
            if not under:
                continue
            rest.pop("page", None)
        out.append({**rest, "items": under} if under else rest)
    return out


def normalise_globals(values: Any, schema: list[dict[str, Any]], page_ids: set[str]) -> dict[str, Any]:
    if not isinstance(values, Mapping):
        raise Conflict("Site values must be an object.")
    name = str(values.get("siteName") or "").strip()[:120]
    if not name:
        raise Conflict("The site needs a name.")
    nav = []
    for entry in values.get("nav") or []:
        item = _menu_item(entry, page_ids)
        if item is None:
            continue
        if entry.get("style") == "button":
            item["style"] = "button"
        nav.append(item)
        if len(nav) > MAX_MENU:
            raise Conflict(f"Up to {MAX_MENU} menu items.")
    out: dict[str, Any] = {"siteName": name, "description": str(values.get("description") or "")[:300], "nav": nav}
    for field in schema:
        raw = values.get(field["key"])
        if field["type"] == "toggle":
            out[field["key"]] = bool(raw)
        elif field["type"] == "number":
            try:
                out[field["key"]] = float(str(raw)) if "." in str(raw) else int(str(raw))
            except (TypeError, ValueError):
                out[field["key"]] = 0
        else:
            out[field["key"]] = str(raw or "")[:20_000]
    return out
