"""Collections: sets of similar items with their own fields, such as blog posts, guides and release
notes.

A collection has
- **fields** (the same field types sections use, plus file, video and tags),
- a **path** (`/blog`): its items live at `/blog/<item slug>`, and its feed at `/blog/feed.xml`,
- an **item page**: an ordinary page marked as the template for every item. Its sections show the
  item through `{{item.title}}`, `{{item.body}}` and so on (the Article section does this for you),
- an **index page** at its path, with a Collection list section.

Items are drafts or published, with a publish date. Published items with a date still in the future
stay hidden until then.
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import UTC, datetime
from typing import Any

from . import redirects, versions
from .db import now, transaction
from .editing import SLUG, Conflict, _unique_slug, check_slug
from .ids import new_id
from .render.fields import FieldError, check_fields
from .sites import NotFound

ITEM_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SORTS = {"-date", "date", "title", "-title"}
ITEM_TYPES = {"text", "markdown", "richtext", "image", "video", "file", "link", "select", "toggle", "number",
              "date", "tags", "list", "gallery"}  # fmt: skip
RESERVED_KEYS = {"id", "slug", "url", "date", "dateISO", "status", "downloads", "downloadUrl"}

PRESETS: dict[str, dict[str, Any]] = {
    "blog": {
        "name": "Blog",
        "path": "/blog",
        "sort": "-date",
        "feed": True,
        "fields": [
            {"key": "title", "type": "text", "label": "Title"},
            {"key": "summary", "type": "text", "label": "Summary", "multiline": True},
            {"key": "author", "type": "text", "label": "Author"},
            {"key": "cover", "type": "image", "label": "Cover image"},
            {"key": "coverAlt", "type": "text", "label": "Cover description"},
            {"key": "video", "type": "video", "label": "Cover video (optional)"},
            {"key": "category", "type": "text", "label": "Category"},
            {"key": "tags", "type": "tags", "label": "Tags"},
            {"key": "body", "type": "markdown", "label": "Article"},
        ],
    },
    "guides": {
        "name": "Guides",
        "path": "/guides",
        "sort": "title",
        "feed": False,
        "fields": [
            {"key": "title", "type": "text", "label": "Title"},
            {"key": "summary", "type": "text", "label": "Summary", "multiline": True},
            {"key": "category", "type": "text", "label": "Category"},
            {"key": "version", "type": "text", "label": "Covers version"},
            {"key": "file", "type": "file", "label": "File to download"},
            {"key": "cover", "type": "image", "label": "Cover image"},
        ],
    },
    "releases": {
        "name": "Releases",
        "path": "/releases",
        "sort": "-date",
        "feed": True,
        "fields": [
            {"key": "title", "type": "text", "label": "Version"},
            {"key": "summary", "type": "text", "label": "Summary", "multiline": True},
            {"key": "body", "type": "markdown", "label": "What's new"},
        ],
    },
}


def slugify(text: str) -> str:
    words = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return words[:80].rstrip("-") or "item"


def _definition(row: sqlite3.Row) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(row["definition"] or "{}")
    return {"id": row["id"], "name": row["name"], **data}


def check_definition(fields: Any, path: str, sort: str) -> None:
    try:
        check_fields(fields)
    except FieldError as exc:
        raise Conflict(str(exc)) from exc
    for f in fields:
        if f["type"] not in ITEM_TYPES:
            raise Conflict(f"{f['key']}: collections can't use {f['type']} fields.")
        if f["key"] in RESERVED_KEYS:
            raise Conflict(f"{f['key']} is used by every item already; choose another key.")
    if not any(f["key"] == "title" for f in fields):
        raise Conflict("A collection needs a title field.")
    if not SLUG.match(path) or path == "/":
        raise Conflict("The address should look like /blog.")
    if sort not in SORTS:
        raise Conflict("Sort by date or title.")


def list_collections(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    out = []
    for row in conn.execute("SELECT * FROM collections ORDER BY name COLLATE NOCASE"):
        counts = conn.execute(
            "SELECT COUNT(*) AS total, SUM(status = 'published') AS published FROM items WHERE collection_id = ?",
            (row["id"],),
        ).fetchone()
        out.append(_definition(row) | {"items": counts["total"], "published": counts["published"] or 0})
    return out


def get(conn: sqlite3.Connection, collection_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM collections WHERE id = ?", (collection_id,)).fetchone()
    if row is None:
        raise NotFound(collection_id)
    return _definition(row)


def _page(conn: sqlite3.Connection, slug: str, title: str, item_template: bool) -> str:
    page_id = new_id("pg", 10)
    sort = conn.execute("SELECT COALESCE(MAX(sort), -1) + 1 FROM pages").fetchone()[0]
    conn.execute(
        "INSERT INTO pages (id, slug, title, seo, is_item_template, sort, status, updated_at)"
        " VALUES (?, ?, ?, '{}', ?, ?, ?, ?)",
        (page_id, _unique_slug(conn, slug), title, int(item_template), sort,
         "published" if not item_template else "draft", now()),
    )  # fmt: skip
    return page_id


def _frame(conn: sqlite3.Connection, placements: dict[str, str]) -> tuple[list[sqlite3.Row], list[sqlite3.Row]]:
    """The home page's header and footer sections, to give new pages the site's frame."""
    home = conn.execute("SELECT id FROM pages WHERE slug = '/'").fetchone()
    if not home:
        return [], []
    rows = conn.execute(
        'SELECT component_id, "values", variant FROM sections WHERE page_id = ? ORDER BY sort', (home["id"],)
    ).fetchall()
    return (
        [r for r in rows if placements.get(r["component_id"]) == "header"],
        [r for r in rows if placements.get(r["component_id"]) == "footer"],
    )


def _add_sections(
    conn: sqlite3.Connection, page_id: str, sections: list[tuple[str, dict[str, Any], str | None]]
) -> None:
    for sort, (component, values, variant) in enumerate(sections):
        conn.execute(
            'INSERT INTO sections (id, page_id, component_id, "values", variant, sort) VALUES (?, ?, ?, ?, ?, ?)',
            (new_id("sec"), page_id, component, json.dumps(values), variant, sort),
        )


def create(
    conn: sqlite3.Connection,
    preset: str,
    placements: dict[str, str],
    name: str | None = None,
    path: str | None = None,
) -> dict[str, Any]:
    """A new collection from a preset (blog, guides, releases) or an empty custom one, with its
    index page and item page made for it."""
    if preset == "custom":
        base: dict[str, Any] = {"name": "Collection", "path": "/collection", "sort": "-date", "feed": False,
                                "fields": [{"key": "title", "type": "text", "label": "Title"},
                                           {"key": "body", "type": "markdown", "label": "Text"}]}  # fmt: skip
    elif preset in PRESETS:
        base = json.loads(json.dumps(PRESETS[preset]))
    else:
        raise Conflict("Choose Blog, Guides, Releases or a custom collection.")
    name = (name or base["name"]).strip()[:80] or base["name"]
    path = check_slug(path or base["path"])
    check_definition(base["fields"], path, base["sort"])
    collection_id = new_id("col", 10)
    layout = {"blog": "grid", "guides": "list", "releases": "timeline"}.get(preset, "list")
    with transaction(conn):
        if conn.execute("SELECT 1 FROM pages WHERE slug = ?", (path,)).fetchone():
            raise Conflict(f"A page already uses {path}. Choose another address for the collection.")
        if any(c["path"] == path for c in list_collections(conn)):
            raise Conflict(f"Another collection already uses {path}.")
        header, footer = _frame(conn, placements)
        frame_top = [(r["component_id"], json.loads(r["values"]), r["variant"]) for r in header]
        frame_bottom = [(r["component_id"], json.loads(r["values"]), r["variant"]) for r in footer]
        index_id = _page(conn, path, name, False)
        if preset == "blog":
            # A blog page (0.17): its Posts section shows the blog's posts, nine at a time, and
            # there's a page for each category and tag.
            listing: tuple[str, dict[str, Any], str | None] = ("core/post-list", {"heading": "", "perPage": 9}, None)
            blog = {"collection": collection_id, "category": "", "tag": "", "archives": True}
            conn.execute("UPDATE pages SET blog = ? WHERE id = ?", (json.dumps(blog), index_id))
        elif preset == "guides":
            listing = ("core/download-list", {"collection": collection_id}, None)
        else:
            listing = ("core/collection-list", {"collection": collection_id}, layout)
        _add_sections(conn, index_id, [
            *frame_top,
            ("core/page-header", {"heading": name}, None),
            listing,
            *frame_bottom,
        ])  # fmt: skip
        item_page = _page(conn, f"{path}/item-template", f"{name}: each item", True)
        _add_sections(conn, item_page, [*frame_top, ("core/article", {}, None), *frame_bottom])
        definition = {"path": path, "sort": base["sort"], "feed": base["feed"], "fields": base["fields"],
                      "itemPage": item_page, "indexPage": index_id, "preset": preset}  # fmt: skip
        conn.execute(
            "INSERT INTO collections (id, name, definition) VALUES (?, ?, ?)",
            (collection_id, name, json.dumps(definition)),
        )
    return get(conn, collection_id)


def update(conn: sqlite3.Connection, collection_id: str, changes: dict[str, Any]) -> dict[str, Any]:
    with transaction(conn):
        current = get(conn, collection_id)
        name = str(changes.get("name", current["name"])).strip()[:80] or current["name"]
        fields = changes.get("fields", current["fields"])
        path = check_slug(str(changes.get("path", current["path"])))
        sort = str(changes.get("sort", current["sort"]))
        check_definition(fields, path, sort)
        if path != current["path"] and any(c["path"] == path for c in list_collections(conn)):
            raise Conflict(f"Another collection already uses {path}.")
        redirects.collection_moved(conn, collection_id, current["path"], path)
        definition = {k: v for k, v in current.items() if k not in ("id", "name")}
        definition |= {"fields": fields, "path": path, "sort": sort, "feed": bool(changes.get("feed", current["feed"]))}
        conn.execute("UPDATE collections SET name = ?, definition = ? WHERE id = ?",
                     (name, json.dumps(definition), collection_id))  # fmt: skip
    return get(conn, collection_id)


def delete(conn: sqlite3.Connection, collection_id: str) -> None:
    """The collection and its items. Its index and item pages stay, so nothing vanishes unseen;
    delete them from Pages if they're no longer wanted."""
    with transaction(conn):
        get(conn, collection_id)
        conn.execute("DELETE FROM collections WHERE id = ?", (collection_id,))


# --------------------------------------------------------------------------- items


def _item(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"], "collection_id": row["collection_id"], "slug": row["slug"],
        "values": json.loads(row["values"] or "{}"), "status": row["status"], "published_at": row["published_at"],
        "downloads": row["downloads"], "created_at": row["created_at"], "updated_at": row["updated_at"],
        "hold": bool(row["hold"]), "live": bool(row["live_version"]), "createdBy": row["created_by"],
    }  # fmt: skip


def list_items(conn: sqlite3.Connection, collection_id: str) -> list[dict[str, Any]]:
    get(conn, collection_id)
    rows = conn.execute(
        "SELECT * FROM items WHERE collection_id = ? ORDER BY COALESCE(published_at, created_at) DESC", (collection_id,)
    ).fetchall()
    return [_item(r) for r in rows]


def get_item(conn: sqlite3.Connection, item_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if row is None:
        raise NotFound(item_id)
    return _item(row)


def _check_date(value: Any) -> str | None:
    if value in (None, ""):
        return None
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError as exc:
        raise Conflict("Dates look like 2026-11-30 or 2026-11-30T09:00.") from exc
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _unique_item_slug(conn: sqlite3.Connection, collection_id: str, wanted: str, ignore: str | None) -> str:
    slug, n = wanted, 2
    while conn.execute(
        "SELECT 1 FROM items WHERE collection_id = ? AND slug = ? AND id IS NOT ?", (collection_id, slug, ignore)
    ).fetchone():
        slug, n = f"{wanted}-{n}", n + 1
    return slug


def _values(values: Any) -> str:
    if not isinstance(values, dict):
        raise Conflict("Item values must be an object.")
    text = json.dumps(values, ensure_ascii=False)
    if len(text.encode()) > 512 * 1024:
        raise Conflict("This item holds too much. Split it up.")
    return text


def create_item(
    conn: sqlite3.Connection, collection_id: str, values: dict[str, Any], created_by: str | None = None
) -> dict[str, Any]:
    get(conn, collection_id)
    title = str(values.get("title") or "Untitled")
    item_id = new_id("itm", 10)
    with transaction(conn):
        slug = _unique_item_slug(conn, collection_id, slugify(title), None)
        conn.execute(
            'INSERT INTO items (id, collection_id, slug, "values", status, published_at, created_at, updated_at,'
            " created_by) VALUES (?, ?, ?, ?, 'draft', NULL, ?, ?, ?)",
            (item_id, collection_id, slug, _values({"title": title, **values}), now(), now(), created_by),
        )
    return get_item(conn, item_id)


def update_item(conn: sqlite3.Connection, item_id: str, changes: dict[str, Any]) -> dict[str, Any]:
    with transaction(conn):
        item = get_item(conn, item_id)
        if "values" in changes:
            conn.execute('UPDATE items SET "values" = ? WHERE id = ?', (_values(changes["values"]), item_id))
            # While a draft keeps the address made from its title, the address follows the title.
            old_title, new_title = str(item["values"].get("title") or ""), str(changes["values"].get("title") or "")
            auto = slugify(old_title)
            if (
                "slug" not in changes
                and item["status"] == "draft"
                and new_title
                and new_title != old_title
                and re.fullmatch(rf"{re.escape(auto)}(?:-\d+)?", item["slug"])
            ):
                new_slug = _unique_item_slug(conn, item["collection_id"], slugify(new_title), item_id)
                conn.execute("UPDATE items SET slug = ? WHERE id = ?", (new_slug, item_id))
                _moved(conn, item, new_slug)
        if "slug" in changes:
            slug = str(changes["slug"]).strip()
            if not ITEM_SLUG.match(slug):
                raise Conflict("Item addresses use lowercase letters, digits and hyphens, like my-first-post.")
            if conn.execute(
                "SELECT 1 FROM items WHERE collection_id = ? AND slug = ? AND id != ?",
                (item["collection_id"], slug, item_id),
            ).fetchone():
                raise Conflict(f"Another item already uses {slug}.")
            conn.execute("UPDATE items SET slug = ? WHERE id = ?", (slug, item_id))
            _moved(conn, item, slug)
        if "status" in changes:
            status = changes["status"]
            if status not in ("draft", "published"):
                raise Conflict("Status is draft or published.")
            conn.execute("UPDATE items SET status = ? WHERE id = ?", (status, item_id))
            if status == "published" and not item["published_at"] and "published_at" not in changes:
                conn.execute("UPDATE items SET published_at = ? WHERE id = ?", (_check_date(now()), item_id))
        if "published_at" in changes:
            conn.execute(
                "UPDATE items SET published_at = ? WHERE id = ?", (_check_date(changes["published_at"]), item_id)
            )
        conn.execute("UPDATE items SET updated_at = ? WHERE id = ?", (now(), item_id))
        versions.checkpoint(conn, "item", item_id)
    return get_item(conn, item_id)


def _moved(conn: sqlite3.Connection, item: dict[str, Any], slug: str) -> None:
    """A live item's old address redirects to its new one."""
    path = get(conn, item["collection_id"])["path"]
    redirects.item_moved(conn, item["id"], f"{path}/{item['slug']}", f"{path}/{slug}")


def delete_item(conn: sqlite3.Connection, item_id: str) -> None:
    with transaction(conn):
        get_item(conn, item_id)
        conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
        conn.execute("DELETE FROM versions WHERE kind = 'item' AND target = ?", (item_id,))


def count_download(conn: sqlite3.Connection, item_id: str) -> None:
    with transaction(conn):
        conn.execute("UPDATE items SET downloads = downloads + 1 WHERE id = ?", (item_id,))
