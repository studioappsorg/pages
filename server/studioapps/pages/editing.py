"""Changing a site's pages and sections.

Every function here takes an open connection to the site's database and runs its change in one
transaction. Checks that need the component library (does this component exist, is this variant
one of its own) happen in the API layer, which has the library.
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from . import redirects, versions
from .db import now, transaction
from .ids import new_id
from .sites import NotFound

SLUG = re.compile(r"^/(?:[a-z0-9]+(?:-[a-z0-9]+)*(?:/[a-z0-9]+(?:-[a-z0-9]+)*)*)?$")
MAX_VALUES_BYTES = 256 * 1024


class Conflict(ValueError):
    """The change can't be made as asked (a slug in use, the last page, …)."""


def slugify(title: str) -> str:
    words = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return "/" + (words[:60].rstrip("-") or "page")


def _unique_slug(conn: sqlite3.Connection, wanted: str, ignore_page: str | None = None) -> str:
    slug, n = wanted, 2
    while conn.execute("SELECT 1 FROM pages WHERE slug = ? AND id IS NOT ?", (slug, ignore_page)).fetchone():
        slug = f"{wanted.rstrip('/')}-{n}" if wanted != "/" else f"/home-{n}"
        n += 1
    return slug


def check_slug(slug: str) -> str:
    slug = slug.strip()
    if not SLUG.match(slug):
        raise Conflict("Addresses start with / and use lowercase letters, digits and hyphens, like /about-us.")
    return slug


def _values_json(values: Any) -> str:
    if not isinstance(values, dict):
        raise Conflict("Section values must be an object.")
    text = json.dumps(values, ensure_ascii=False)
    if len(text.encode()) > MAX_VALUES_BYTES:
        raise Conflict("This section holds too much content. Split it into more sections.")
    return text


def _require_page(conn: sqlite3.Connection, page_id: str) -> sqlite3.Row:
    row: sqlite3.Row | None = conn.execute("SELECT * FROM pages WHERE id = ?", (page_id,)).fetchone()
    if row is None:
        raise NotFound(page_id)
    return row


def _touch_page(conn: sqlite3.Connection, page_id: str) -> None:
    conn.execute("UPDATE pages SET updated_at = ? WHERE id = ?", (now(), page_id))
    versions.checkpoint(conn, "page", page_id)


# --------------------------------------------------------------------------- pages


def create_page(conn: sqlite3.Connection, title: str, slug: str | None) -> str:
    title = title.strip()[:200] or "New page"
    with transaction(conn):
        wanted = check_slug(slug) if slug else slugify(title)
        if slug and conn.execute("SELECT 1 FROM pages WHERE slug = ?", (wanted,)).fetchone():
            raise Conflict(f"Another page already uses {wanted}.")
        page_id = new_id("pg", 10)
        sort = conn.execute("SELECT COALESCE(MAX(sort), -1) + 1 FROM pages").fetchone()[0]
        conn.execute(
            "INSERT INTO pages (id, slug, title, seo, sort, status, updated_at) VALUES (?, ?, ?, '{}', ?, 'draft', ?)",
            (page_id, _unique_slug(conn, wanted), title, sort, now()),
        )
    return page_id


def update_page(conn: sqlite3.Connection, page_id: str, changes: dict[str, Any]) -> None:
    with transaction(conn):
        _require_page(conn, page_id)
        if "title" in changes:
            title = str(changes["title"]).strip()[:200]
            if not title:
                raise Conflict("A page needs a title.")
            conn.execute("UPDATE pages SET title = ? WHERE id = ?", (title, page_id))
        if "slug" in changes:
            slug = check_slug(str(changes["slug"]))
            if conn.execute("SELECT 1 FROM pages WHERE slug = ? AND id != ?", (slug, page_id)).fetchone():
                raise Conflict(f"Another page already uses {slug}.")
            old = conn.execute("SELECT slug FROM pages WHERE id = ?", (page_id,)).fetchone()["slug"]
            conn.execute("UPDATE pages SET slug = ? WHERE id = ?", (slug, page_id))
            redirects.page_moved(conn, page_id, old, slug)
        if "status" in changes:
            if changes["status"] not in ("draft", "published"):
                raise Conflict("Status is draft or published.")
            conn.execute("UPDATE pages SET status = ? WHERE id = ?", (changes["status"], page_id))
        if "seo" in changes:
            seo = changes["seo"]
            if not isinstance(seo, dict):
                raise Conflict("SEO settings must be an object.")
            clean = {
                "description": str(seo.get("description") or "")[:300],
                "noindex": bool(seo.get("noindex")),
            }
            conn.execute("UPDATE pages SET seo = ? WHERE id = ?", (json.dumps(clean), page_id))
        if "blog" in changes:
            from .render.posts import Blog

            blog = Blog.of(changes["blog"])
            if (
                blog.collection
                and not conn.execute("SELECT 1 FROM collections WHERE id = ?", (blog.collection,)).fetchone()
            ):
                raise Conflict("Choose one of the site's collections.")
            conn.execute(
                "UPDATE pages SET blog = ? WHERE id = ?",
                (json.dumps(blog.as_dict() if blog.collection else {}), page_id),
            )
        _touch_page(conn, page_id)


def pages_in_use(conn: sqlite3.Connection) -> dict[str, str]:
    """Pages a collection can't do without (its list, and the page that shows each item): its name."""
    out: dict[str, str] = {}
    for row in conn.execute("SELECT name, definition FROM collections ORDER BY name"):
        definition = json.loads(row["definition"] or "{}")
        for key in ("indexPage", "itemPage"):
            if definition.get(key):
                out.setdefault(str(definition[key]), row["name"])
    raw = json.loads(conn.execute("SELECT settings FROM site").fetchone()["settings"] or "{}")
    if (raw.get("integrations") or {}).get("shop"):
        for key in ("index", "item"):
            if (raw.get("shop") or {}).get(key):
                out.setdefault(str(raw["shop"][key]), "Shop")
    return out


def delete_pages(conn: sqlite3.Connection, page_ids: list[str]) -> None:
    """Delete pages with their sections and history, all of them or none. Menu entries that led to
    them go too: one pointing nowhere would stop the menu from being saved."""
    gone = list(dict.fromkeys(page_ids))
    with transaction(conn):
        pages = [_require_page(conn, page_id) for page_id in gone]
        if conn.execute("SELECT COUNT(*) FROM pages").fetchone()[0] <= len(gone):
            raise Conflict("A site needs at least one page.")
        in_use = pages_in_use(conn)
        for page in pages:
            if page["slug"] == "/":
                raise Conflict("This is the home page. Give another page the address / first.")
            if page["id"] in in_use:
                raise Conflict(f"{page['title']} is needed by {in_use[page['id']]}. Delete {in_use[page['id']]} first.")
        for page_id in gone:
            conn.execute("DELETE FROM pages WHERE id = ?", (page_id,))
            conn.execute("DELETE FROM versions WHERE kind = 'page' AND target = ?", (page_id,))
        site = conn.execute("SELECT globals FROM site").fetchone()
        globals_ = json.loads((site["globals"] if site else None) or "{}")
        nav = globals_.get("nav") or []
        from .site_settings import keep_menu  # it uses this module's Conflict

        kept = keep_menu(nav, lambda n: n.get("page") not in gone)
        if kept != nav:
            conn.execute("UPDATE site SET globals = ?, updated_at = ?", (json.dumps({**globals_, "nav": kept}), now()))


def delete_page(conn: sqlite3.Connection, page_id: str) -> None:
    delete_pages(conn, [page_id])


def duplicate_page(conn: sqlite3.Connection, page_id: str) -> str:
    with transaction(conn):
        page = _require_page(conn, page_id)
        new_page = new_id("pg", 10)
        base = page["slug"] if page["slug"] != "/" else "/home"
        conn.execute(
            "INSERT INTO pages (id, slug, title, seo, sort, status, updated_at) VALUES (?, ?, ?, ?, ?, 'draft', ?)",
            (
                new_page,
                _unique_slug(conn, base + "-copy"),
                f"{page['title']} (copy)",
                page["seo"],
                page["sort"] + 1,
                now(),
            ),
        )
        conn.execute("UPDATE pages SET sort = sort + 1 WHERE sort > ? AND id != ?", (page["sort"], new_page))
        for row in conn.execute(
            'SELECT component_id, component_version, "values", variant, sort FROM sections WHERE page_id = ?',
            (page_id,),
        ).fetchall():
            conn.execute(
                'INSERT INTO sections (id, page_id, component_id, component_version, "values", variant, sort)'
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    new_id("sec"),
                    new_page,
                    row["component_id"],
                    row["component_version"],
                    row["values"],
                    row["variant"],
                    row["sort"],
                ),
            )
    return new_page


def _reorder(conn: sqlite3.Connection, table: str, ids: list[str], existing: list[str]) -> None:
    if sorted(ids) != sorted(existing):
        raise Conflict("The new order must list every item exactly once.")
    for sort, item in enumerate(ids):
        conn.execute(f"UPDATE {table} SET sort = ? WHERE id = ?", (sort, item))  # table is one of two fixed names


def order_pages(conn: sqlite3.Connection, ids: list[str]) -> None:
    with transaction(conn):
        existing = [r[0] for r in conn.execute("SELECT id FROM pages")]
        _reorder(conn, "pages", ids, existing)


# --------------------------------------------------------------------------- sections


def section_row(conn: sqlite3.Connection, section_id: str) -> sqlite3.Row:
    row: sqlite3.Row | None = conn.execute(
        'SELECT id, page_id, component_id, "values", variant, sort FROM sections WHERE id = ?', (section_id,)
    ).fetchone()
    if row is None:
        raise NotFound(section_id)
    return row


def section_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "page_id": row["page_id"],
        "component": row["component_id"],
        "variant": row["variant"],
        "values": json.loads(row["values"] or "{}"),
    }


def add_section(
    conn: sqlite3.Connection,
    page_id: str,
    component_id: str,
    component_version: str,
    values: dict[str, Any],
    variant: str | None,
    position: int | None,
) -> str:
    values_text = _values_json(values)
    with transaction(conn):
        _require_page(conn, page_id)
        count = conn.execute("SELECT COUNT(*) FROM sections WHERE page_id = ?", (page_id,)).fetchone()[0]
        at = count if position is None else max(0, min(position, count))
        conn.execute("UPDATE sections SET sort = sort + 1 WHERE page_id = ? AND sort >= ?", (page_id, at))
        section_id = new_id("sec")
        conn.execute(
            'INSERT INTO sections (id, page_id, component_id, component_version, "values", variant, sort)'
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (section_id, page_id, component_id, component_version, values_text, variant, at),
        )
        _touch_page(conn, page_id)
    return section_id


def update_section(conn: sqlite3.Connection, section_id: str, changes: dict[str, Any]) -> None:
    with transaction(conn):
        row = section_row(conn, section_id)
        if "values" in changes:
            conn.execute('UPDATE sections SET "values" = ? WHERE id = ?', (_values_json(changes["values"]), section_id))
        if "variant" in changes:
            conn.execute("UPDATE sections SET variant = ? WHERE id = ?", (changes["variant"], section_id))
        _touch_page(conn, row["page_id"])


def delete_section(conn: sqlite3.Connection, section_id: str) -> None:
    with transaction(conn):
        row = section_row(conn, section_id)
        conn.execute("DELETE FROM sections WHERE id = ?", (section_id,))
        conn.execute(
            "UPDATE sections SET sort = sort - 1 WHERE page_id = ? AND sort > ?",
            (row["page_id"], row["sort"]),
        )
        _touch_page(conn, row["page_id"])


def order_sections(conn: sqlite3.Connection, page_id: str, ids: list[str]) -> None:
    with transaction(conn):
        _require_page(conn, page_id)
        existing = [r[0] for r in conn.execute("SELECT id FROM sections WHERE page_id = ?", (page_id,))]
        _reorder(conn, "sections", ids, existing)
        _touch_page(conn, page_id)


def copy_section(conn: sqlite3.Connection, section_id: str, to_page: str | None) -> str:
    """Copy a section: right after itself on the same page, or to the end of another page."""
    row = section_row(conn, section_id)
    target = to_page or row["page_id"]
    position = row["sort"] + 1 if target == row["page_id"] else None
    return add_section(
        conn,
        target,
        row["component_id"],
        conn.execute("SELECT component_version FROM sections WHERE id = ?", (section_id,)).fetchone()[0] or "",
        json.loads(row["values"] or "{}"),
        row["variant"],
        position,
    )
