"""Redirects (0.19): old addresses that send visitors on to new ones.

- **Automatic:** when a page or collection item that's live (published at least once) changes its
  address, or a collection its path, the old address redirects to the new one. Chains are kept short
  (A→B then B→C makes A→C), and moving back to an old address drops its redirect.
- **Your own:** Settings → Redirects adds any old address (an old site's, say) pointing at a page here
  or another site.

Published sites get them three ways, so they work on any host:

- `_ps/redirects.json`: PublishStudio's own hosting answers with a 301 (permanent) redirect;
- `_redirects`: the format Netlify and Cloudflare Pages read;
- a small page at each old address that forwards (and tells search engines the new address).

A redirect whose old address is now a real page is left out: the page wins.
"""

from __future__ import annotations

import re
import sqlite3
from typing import Any

from .db import now

_PATH = re.compile(r"^/(?:[A-Za-z0-9._~%!$&'()*+,;=:@-]+/?)*$")
_URL = re.compile(r"^https?://[^\s\"<>]+$")


class RedirectError(ValueError):
    pass


def clean_path(value: Any) -> str:
    """ "/old/" or "old" → "/old" (the form every redirect is kept in)."""
    text = str(value or "").strip()
    text = text.split("#", 1)[0].split("?", 1)[0]
    if not text.startswith("/"):
        text = "/" + text
    text = re.sub(r"/{2,}", "/", text)
    text = text.rstrip("/") or "/"
    if not _PATH.match(text) or len(text) > 300 or ".." in text.split("/"):
        raise RedirectError(f"{value!r} isn't an address on this site (like /old-page).")
    return text


def clean_target(value: Any) -> str:
    text = str(value or "").strip()
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", text) and not _URL.match(text):
        raise RedirectError("Redirect to an address on this site (/page) or an https:// one.")
    if _URL.match(text):
        if len(text) > 500:
            raise RedirectError("That address is too long.")
        return text
    return clean_path(text)


def add(conn: sqlite3.Connection, old: str, new: str, kind: str = "auto") -> None:
    """`old` now redirects to `new` (both site paths, or `new` an https:// address)."""
    old, new = clean_path(old), clean_target(new)
    if old == new or old == "/":
        return
    # Moving back: the new address is a real one again.
    conn.execute("DELETE FROM redirects WHERE from_path = ?", (new,))
    # Keep chains short: whatever pointed at the old address now points at the new one.
    conn.execute("UPDATE redirects SET to_path = ? WHERE to_path = ?", (new, old))
    conn.execute("DELETE FROM redirects WHERE from_path = to_path")
    conn.execute(
        "INSERT INTO redirects (from_path, to_path, kind, created_at) VALUES (?, ?, ?, ?)"
        " ON CONFLICT (from_path) DO UPDATE SET to_path = excluded.to_path, kind = excluded.kind,"
        " created_at = excluded.created_at",
        (old, new, kind, now()),
    )


def remove(conn: sqlite3.Connection, old: str) -> bool:
    return conn.execute("DELETE FROM redirects WHERE from_path = ?", (clean_path(old),)).rowcount > 0


def listing(conn: sqlite3.Connection, taken: set[str] | None = None) -> list[dict[str, Any]]:
    """Every redirect, newest first. `taken`: addresses a page or item uses now (those redirects are
    shadowed by the page)."""
    return [
        {"from": r["from_path"], "to": r["to_path"], "kind": r["kind"], "at": r["created_at"],
         "shadowed": bool(taken and r["from_path"] in taken)}
        for r in conn.execute("SELECT * FROM redirects ORDER BY created_at DESC, from_path")
    ]  # fmt: skip


def table(conn: sqlite3.Connection, taken: set[str]) -> dict[str, str]:
    """{old: new} for publishing: the ones no page has taken back."""
    return {
        r["from_path"]: r["to_path"] for r in conn.execute("SELECT * FROM redirects") if r["from_path"] not in taken
    }


def page_moved(conn: sqlite3.Connection, page_id: str, old_slug: str, new_slug: str) -> None:
    """A page changed address: redirect the old one if the page has been live."""
    row = conn.execute("SELECT live_version FROM pages WHERE id = ?", (page_id,)).fetchone()
    if row is not None and row["live_version"] and old_slug != new_slug:
        add(conn, old_slug, new_slug)


def item_moved(conn: sqlite3.Connection, item_id: str, old_path: str, new_path: str) -> None:
    row = conn.execute("SELECT live_version FROM items WHERE id = ?", (item_id,)).fetchone()
    if row is not None and row["live_version"] and old_path != new_path:
        add(conn, old_path, new_path)


def collection_moved(conn: sqlite3.Connection, collection_id: str, old_path: str, new_path: str) -> None:
    """A collection changed path: each live item's old address redirects to its new one."""
    if old_path == new_path:
        return
    for row in conn.execute(
        "SELECT slug FROM items WHERE collection_id = ? AND live_version IS NOT NULL", (collection_id,)
    ).fetchall():
        add(conn, f"{old_path}/{row['slug']}", f"{new_path}/{row['slug']}")
