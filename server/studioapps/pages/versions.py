"""History and drafts (0.18).

Every page and collection item keeps **versions**: snapshots of everything about it.

- **Edited:** while you work, the state is kept at most every ten minutes, so there's always a
  recent point to go back to.
- **Published:** each publish keeps what went live, and records it as the **live version**.
- **Restored:** going back to a version keeps the state just before, so a restore can be undone.

**Changes since publishing** are pages and items whose state differs from their live version.
A page or item can **hold back** its changes: publishing then keeps its live version on the site
until the hold is let go (or it's chosen in the Publish dialog). Something never published has no
live version, so publishing uses it as it is.

Each target keeps its 60 newest versions (the live one is never removed).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from .db import now
from .ids import new_id

EVERY = timedelta(minutes=10)
KEEP = 60
KINDS = ("page", "item")


class NotFound(LookupError):
    pass


# --------------------------------------------------------------------------- states


def page_state(conn: sqlite3.Connection, page_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT title, slug, seo, blog, status, design FROM pages WHERE id = ?", (page_id,)).fetchone()
    if row is None:
        return None
    sections = [
        {"id": r["id"], "component": r["component_id"], "values": json.loads(r["values"] or "{}"), "variant": r["variant"]}
        for r in conn.execute(
            'SELECT id, component_id, "values", variant FROM sections WHERE page_id = ? ORDER BY sort', (page_id,)
        )
    ]  # fmt: skip
    return {
        "title": row["title"], "slug": row["slug"], "seo": json.loads(row["seo"] or "{}"),
        "blog": json.loads(row["blog"] or "{}"), "status": row["status"],
        "design": json.loads(row["design"]) if row["design"] else None, "sections": sections,
    }  # fmt: skip


def item_state(conn: sqlite3.Connection, item_id: str) -> dict[str, Any] | None:
    row = conn.execute('SELECT slug, "values", status, published_at FROM items WHERE id = ?', (item_id,)).fetchone()
    if row is None:
        return None
    return {
        "slug": row["slug"], "values": json.loads(row["values"] or "{}"), "status": row["status"],
        "published_at": row["published_at"],
    }  # fmt: skip


def state(conn: sqlite3.Connection, kind: str, target: str) -> dict[str, Any] | None:
    return page_state(conn, target) if kind == "page" else item_state(conn, target)


def digest(content: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:20]


def _table(kind: str) -> str:
    if kind not in KINDS:
        raise ValueError(kind)
    return "pages" if kind == "page" else "items"


# --------------------------------------------------------------------------- keeping versions


def keep(conn: sqlite3.Connection, kind: str, target: str, reason: str, user: str = "",
         content: dict[str, Any] | None = None) -> str | None:  # fmt: skip
    """Keep the target's state (or `content`) as a version, unless it's the same as the newest one
    with this reason. Returns the version's id (the existing one when nothing changed)."""
    content = content if content is not None else state(conn, kind, target)
    if content is None:
        return None
    mark = digest(content)
    newest = conn.execute(
        "SELECT id, digest FROM versions WHERE kind = ? AND target = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
        (kind, target),
    ).fetchone()
    if newest is not None and newest["digest"] == mark and reason in ("edited", "published"):
        return str(newest["id"])
    vid = new_id("ver", 12)
    conn.execute(
        "INSERT INTO versions (id, kind, target, content, digest, reason, created_at, created_by)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (vid, kind, target, json.dumps(content, ensure_ascii=False), mark, reason, now(), user[:120]),
    )
    _prune(conn, kind, target)
    return vid


def checkpoint(conn: sqlite3.Connection, kind: str, target: str, user: str = "") -> None:
    """After an edit: keep the state if the newest version is more than ten minutes old."""
    newest = conn.execute(
        "SELECT created_at FROM versions WHERE kind = ? AND target = ? ORDER BY created_at DESC LIMIT 1",
        (kind, target),
    ).fetchone()
    if newest is not None:
        when = datetime.fromisoformat(str(newest["created_at"]).replace("Z", "+00:00"))
        if datetime.now(UTC) - when < EVERY:
            return
    keep(conn, kind, target, "edited", user)
    from . import hooks

    hooks.fire(conn, "saved", {"what": "post" if kind == "item" else "page", "id": target, "by": user})


def _prune(conn: sqlite3.Connection, kind: str, target: str) -> None:
    live = conn.execute(f"SELECT live_version FROM {_table(kind)} WHERE id = ?", (target,)).fetchone()
    old = conn.execute(
        "SELECT id FROM versions WHERE kind = ? AND target = ? ORDER BY created_at DESC, rowid DESC LIMIT -1 OFFSET ?",
        (kind, target, KEEP),
    ).fetchall()
    for row in old:
        if live is None or row["id"] != live["live_version"]:
            conn.execute("DELETE FROM versions WHERE id = ?", (row["id"],))


# --------------------------------------------------------------------------- reading


def listing(conn: sqlite3.Connection, kind: str, target: str) -> list[dict[str, Any]]:
    live = conn.execute(f"SELECT live_version FROM {_table(kind)} WHERE id = ?", (target,)).fetchone()
    if live is None:
        raise NotFound(target)
    rows = conn.execute(
        "SELECT id, digest, reason, created_at, created_by FROM versions WHERE kind = ? AND target = ?"
        " ORDER BY created_at DESC, rowid DESC",
        (kind, target),
    ).fetchall()
    current = state(conn, kind, target)
    now_digest = digest(current) if current else ""
    return [
        {"id": r["id"], "reason": r["reason"], "at": r["created_at"], "by": r["created_by"],
         "live": r["id"] == live["live_version"], "current": r["digest"] == now_digest}
        for r in rows
    ]  # fmt: skip


def version(conn: sqlite3.Connection, kind: str, target: str, version_id: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT content FROM versions WHERE id = ? AND kind = ? AND target = ?", (version_id, kind, target)
    ).fetchone()
    if row is None:
        raise NotFound(version_id)
    content: dict[str, Any] = json.loads(row["content"])
    return content


def live_content(conn: sqlite3.Connection, kind: str, target: str) -> dict[str, Any] | None:
    row = conn.execute(
        f"SELECT v.content FROM {_table(kind)} t JOIN versions v ON v.id = t.live_version WHERE t.id = ?",
        (target,),
    ).fetchone()
    return json.loads(row["content"]) if row else None


@dataclass(frozen=True, slots=True)
class Change:
    kind: str
    id: str
    title: str
    where: str  # the page's address, or the item's collection name
    new: bool  # never published
    hold: bool
    removed: bool = False  # live, but not published any more (a draft now)

    def as_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "id": self.id, "title": self.title, "where": self.where, "new": self.new,
                "hold": self.hold, "removed": self.removed}  # fmt: skip


def changes(conn: sqlite3.Connection) -> list[Change]:
    """Pages and items that would look different on the site after publishing (drafts that were
    never published aren't changes: they stay off the site either way)."""
    out: list[Change] = []
    for row in conn.execute("SELECT id, title, slug, status, hold, is_item_template FROM pages ORDER BY sort, title"):
        current = page_state(conn, row["id"])
        live = live_content(conn, "page", row["id"])
        if current is None or (live is None and row["status"] != "published"):
            continue
        if live is None or digest(live) != digest(current):
            out.append(Change("page", row["id"], row["title"], row["slug"], live is None, bool(row["hold"]),
                              removed=live is not None and live.get("status") == "published" and row["status"] != "published"))  # fmt: skip
    for row in conn.execute(
        'SELECT i.id, i."values", i.status, i.hold, c.name FROM items i JOIN collections c ON c.id = i.collection_id'
        " ORDER BY c.name, i.published_at DESC"
    ):
        current = item_state(conn, row["id"])
        live = live_content(conn, "item", row["id"])
        if current is None or (live is None and row["status"] != "published"):
            continue
        if live is None or digest(live) != digest(current):
            title = str(json.loads(row["values"] or "{}").get("title") or "Untitled")
            out.append(Change("item", row["id"], title, row["name"], live is None, bool(row["hold"]),
                              removed=live is not None and live.get("status") == "published" and row["status"] != "published"))  # fmt: skip
    return out


def changed_ids(conn: sqlite3.Connection) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {"page": set(), "item": set()}
    for c in changes(conn):
        found[c.kind].add(c.id)
    return found


def set_hold(conn: sqlite3.Connection, kind: str, target: str, hold: bool) -> None:
    cur = conn.execute(f"UPDATE {_table(kind)} SET hold = ? WHERE id = ?", (int(hold), target))
    if cur.rowcount == 0:
        raise NotFound(target)


# --------------------------------------------------------------------------- publishing


@dataclass(frozen=True, slots=True)
class Selection:
    """What a publish takes as it is now. None means everything not held back."""

    pages: frozenset[str] | None = None
    items: frozenset[str] | None = None

    def takes(self, kind: str, target: str, hold: bool) -> bool:
        chosen = self.pages if kind == "page" else self.items
        return (not hold) if chosen is None else target in chosen


def held_back(conn: sqlite3.Connection, selection: Selection) -> dict[str, dict[str, dict[str, Any]]]:
    """The live versions to publish instead of the current state: `{"page": {id: content}, "item": …}`
    for changed targets the selection leaves out that have been published before."""
    out: dict[str, dict[str, dict[str, Any]]] = {"page": {}, "item": {}}
    for change in changes(conn):
        if change.new or selection.takes(change.kind, change.id, change.hold):
            continue
        live = live_content(conn, change.kind, change.id)
        if live is not None:
            out[change.kind][change.id] = live
    return out


def mark_published(conn: sqlite3.Connection, held: dict[str, dict[str, dict[str, Any]]], user: str) -> None:
    """After a publish: everything that went out as it is now gets a published version, which is its
    live version."""
    for kind in KINDS:
        table = _table(kind)
        for row in conn.execute(f"SELECT id FROM {table}").fetchall():
            if row["id"] in held[kind]:
                continue
            current = state(conn, kind, row["id"])
            if current is None:
                continue
            live = live_content(conn, kind, row["id"])
            if live is not None and digest(live) == digest(current):
                continue
            if live is None and current.get("status") != "published":
                continue  # a draft never published: nothing went out
            vid = keep(conn, kind, row["id"], "published", user, current)
            conn.execute(f"UPDATE {table} SET live_version = ?, hold = 0 WHERE id = ?", (vid, row["id"]))


# --------------------------------------------------------------------------- restoring


def restore(conn: sqlite3.Connection, kind: str, target: str, version_id: str, user: str = "") -> None:
    """Put a version back (keeping the state just before as a version of its own)."""
    content = version(conn, kind, target, version_id)
    keep(conn, kind, target, "before-restore", user)
    if kind == "page":
        _restore_page(conn, target, content)
    else:
        _restore_item(conn, target, content)
    keep(conn, kind, target, "restored", user)


def _restore_page(conn: sqlite3.Connection, page_id: str, content: dict[str, Any]) -> None:
    slug = str(content.get("slug") or "")
    taken = conn.execute("SELECT 1 FROM pages WHERE slug = ? AND id != ?", (slug, page_id)).fetchone()
    conn.execute(
        "UPDATE pages SET title = ?, seo = ?, blog = ?, design = ?, updated_at = ? WHERE id = ?",
        (str(content.get("title") or "Page"), json.dumps(content.get("seo") or {}), json.dumps(content.get("blog") or {}),
         json.dumps(content["design"]) if content.get("design") else None, now(), page_id),
    )  # fmt: skip
    if slug and not taken:
        conn.execute("UPDATE pages SET slug = ? WHERE id = ?", (slug, page_id))
    conn.execute("DELETE FROM sections WHERE page_id = ?", (page_id,))
    for n, s in enumerate(content.get("sections") or []):
        sid = str(s.get("id") or new_id("sec", 12))
        if conn.execute("SELECT 1 FROM sections WHERE id = ?", (sid,)).fetchone():
            sid = new_id("sec", 12)
        conn.execute(
            'INSERT INTO sections (id, page_id, component_id, "values", variant, sort) VALUES (?, ?, ?, ?, ?, ?)',
            (sid, page_id, str(s.get("component") or ""), json.dumps(s.get("values") or {}), s.get("variant"), n),
        )


def _restore_item(conn: sqlite3.Connection, item_id: str, content: dict[str, Any]) -> None:
    """An item's content comes back; whether it's published, and when, stay as they are."""
    conn.execute(
        'UPDATE items SET "values" = ?, updated_at = ? WHERE id = ?',
        (json.dumps(content.get("values") or {}), now(), item_id),
    )
