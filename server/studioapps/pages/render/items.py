"""Collections in the renderer: preparing items for placeholders, Collection fields in sections
(which become the list of items), item pages, and RSS feeds."""

from __future__ import annotations

import html
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import format_datetime
from typing import Any

from .fields import prepare

Resolve = Callable[[str], str]


@dataclass(slots=True)
class ItemData:
    id: str
    slug: str
    values: dict[str, Any]
    status: str
    published_at: str | None
    downloads: int = 0
    draw: Callable[[str, Resolve], dict[str, Any]] | None = None
    """Something else's item, a product say, gives its own values: (its address, resolve)."""


@dataclass(slots=True)
class CollectionData:
    id: str
    name: str
    path: str
    sort: str
    feed: bool
    fields: list[dict[str, Any]]
    item_page: str | None
    items: list[ItemData] = field(default_factory=list)

    def item_url(self, item: ItemData) -> str:
        return f"{self.path}/{item.slug}"


def _moment(stamp: str | None) -> datetime | None:
    if not stamp:
        return None
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None


def human_date(stamp: str | None) -> str:
    moment = _moment(stamp)
    return f"{moment.day} {moment:%B %Y}" if moment else ""


def human_size(size: int) -> str:
    if size < 1024 * 1024:
        return f"{max(1, round(size / 1024))} KB"
    return f"{size / 1024 / 1024:.1f} MB"


def visible(collection: CollectionData, at: datetime | None = None) -> list[ItemData]:
    """Published items whose date has come, in the collection's order."""
    at = at or datetime.now(UTC)
    shown = [
        i for i in collection.items
        if i.status == "published" and (m := _moment(i.published_at)) is not None and m <= at
    ]  # fmt: skip
    key = collection.sort.lstrip("-")
    reverse = collection.sort.startswith("-")
    if key == "title":
        shown.sort(key=lambda i: str(i.values.get("title", "")).casefold(), reverse=reverse)
    else:
        shown.sort(key=lambda i: i.published_at or "", reverse=reverse)
    return shown


def reading_time(body: Any) -> str:
    """ "4 min read" for a post's text (about 220 words a minute), or "" when there's none."""
    words = len(re.findall(r"[\w'\u2019]+", str(body or "")))
    return f"{max(1, round(words / 220))} min read" if words else ""


def prepare_item(
    collection: CollectionData, item: ItemData, resolve: Resolve, media: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    if item.draw is not None:
        return item.draw(collection.item_url(item), resolve)
    values = prepare(collection.fields, item.values, resolve)
    values |= {
        "id": item.id,
        "slug": item.slug,
        "url": resolve(collection.item_url(item)),
        "date": human_date(item.published_at),
        "dateISO": (item.published_at or "")[:10],
        "status": item.status,
        "downloads": item.downloads,
        "_coverPath": str(item.values.get("cover") or ""),
        "readingTime": reading_time(item.values.get("body")),
    }
    for f in collection.fields:
        if f["type"] != "file":
            continue
        meta = media.get(str(item.values.get(f["key"]) or ""))
        if meta:
            kind = {"application/pdf": "PDF", "video/mp4": "MP4", "video/webm": "WebM"}.get(str(meta.get("mime")), "")
            values[f"{f['key']}Size"] = human_size(int(meta.get("size") or 0))
            values[f"{f['key']}Pages"] = meta.get("pages") or ""
            values[f"{f['key']}Type"] = kind
            values.setdefault("downloadUrl", resolve(f"/dl/{item.id}"))
    return values


def list_values(
    collection: CollectionData,
    section_values: Mapping[str, Any],
    resolve: Resolve,
    media: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """The items a Collection section shows, after its own filters (category, tag, limit)."""
    items = visible(collection)
    category = str(section_values.get("category") or "").strip().casefold()
    tag = str(section_values.get("tag") or "").strip().casefold()
    if category:
        items = [i for i in items if str(i.values.get("category", "")).strip().casefold() == category]
    if tag:
        items = [i for i in items if tag in {str(t).strip().casefold() for t in _tags(i.values.get("tags"))}]
    try:
        limit = int(section_values.get("limit") or 0)
    except (TypeError, ValueError):
        limit = 0
    if limit > 0:
        items = items[:limit]
    return [prepare_item(collection, i, resolve, media) for i in items]


def _tags(raw: Any) -> list[str]:
    return [str(t) for t in raw] if isinstance(raw, list) else str(raw or "").split(",")


def groups(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Items grouped by category, in order of first appearance; items with none come last."""
    out: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        out.setdefault(str(item.get("category") or "").strip(), []).append(item)
    named = [{"name": k, "items": v} for k, v in out.items() if k]
    return named + ([{"name": "", "items": out[""]}] if "" in out else [])


def sample_item(collection: CollectionData) -> ItemData:
    """What an item page shows while you're designing it: the newest item, or a stand-in."""
    if collection.items:
        return sorted(collection.items, key=lambda i: i.published_at or "", reverse=True)[0]
    return ItemData(
        "sample", "example", {"title": f"An example from {collection.name}",
                              "summary": "Your items will show here, one page each.",
                              "body": "This is where the item's text goes. Add an item to see it here."},
        "draft", datetime.now(UTC).isoformat(),
    )  # fmt: skip


def rss(site_name: str, description: str, collection: CollectionData, origin: str, resolve: Resolve,
        media: Mapping[str, Mapping[str, Any]]) -> str:  # fmt: skip
    """An RSS 2.0 feed of the collection's newest 30 items."""

    def absolute(url: str) -> str:
        return url if url.startswith(("http://", "https://")) else f"{origin.rstrip('/')}{url}"

    entries = []
    for item in visible(collection)[:30]:
        values = prepare_item(collection, item, resolve, media)
        moment = _moment(item.published_at) or datetime.now(UTC)
        body = str(values.get("body") or "")
        entries.append(
            "<item>"
            f"<title>{html.escape(str(values.get('title', '')))}</title>"
            f"<link>{html.escape(absolute(values['url']))}</link>"
            f'<guid isPermaLink="false">{html.escape(item.id)}</guid>'
            f"<pubDate>{format_datetime(moment)}</pubDate>"
            f"<description>{html.escape(str(values.get('summary') or ''))}</description>"
            + (f"<content:encoded>{html.escape(body)}</content:encoded>" if body else "")
            + "</item>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/" '
        'xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
        f"<title>{html.escape(f'{site_name}: {collection.name}')}</title>"
        f"<link>{html.escape(absolute(resolve(collection.path)))}</link>"
        f'<atom:link href="{html.escape(absolute(resolve(collection.path + "/feed.xml")))}" rel="self" '
        'type="application/rss+xml"/>'
        f"<description>{html.escape(description)}</description>"
        f"<lastBuildDate>{format_datetime(datetime.now(UTC))}</lastBuildDate>" + "".join(entries) + "</channel></rss>\n"
    )
