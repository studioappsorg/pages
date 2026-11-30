"""Site-wide values ("globals"): the site's name and description, its navigation, and any values
the owner adds themselves (an app address, a phone number, a daily limit…), which every template
can show with {{globals.<key>}}.

The owner describes their own values with a small field list (the same field types components use,
minus lists), kept in the site's settings as `globals_schema`.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .editing import Conflict
from .render.fields import KEY, FieldError, check_fields, safe_url

RESERVED = {"siteName", "description", "nav"}
CUSTOM_TYPES = {"text", "markdown", "image", "link", "number", "toggle"}
MAX_CUSTOM = 40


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


def normalise_globals(values: Any, schema: list[dict[str, Any]], page_ids: set[str]) -> dict[str, Any]:
    if not isinstance(values, Mapping):
        raise Conflict("Site values must be an object.")
    name = str(values.get("siteName") or "").strip()[:120]
    if not name:
        raise Conflict("The site needs a name.")
    nav = []
    for entry in values.get("nav") or []:
        if not isinstance(entry, Mapping):
            continue
        label = str(entry.get("label") or "").strip()[:60]
        if not label:
            continue
        item: dict[str, Any] = {"label": label}
        page = str(entry.get("page") or "")
        if page:
            if page not in page_ids:
                raise Conflict(f"The menu item {label} points at a page that doesn't exist.")
            item["page"] = page
        else:
            link = safe_url(entry.get("link"))
            if not link:
                raise Conflict(f"The menu item {label} needs a page or a safe address.")
            item["link"] = link
        if entry.get("style") == "button":
            item["style"] = "button"
        nav.append(item)
        if len(nav) > 20:
            raise Conflict("Up to 20 menu items.")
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
