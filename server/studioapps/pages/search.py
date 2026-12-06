"""
Pages ·
server/studioapps/pages/search.py

Finding pages and posts (collection items) across an account's sites, for StudioHub's search
everywhere (contract 2, design §7.4). Each site counts for the people who may work on it, as in
Pages itself: owners everywhere; a site's managers and editors its pages and posts; its authors
its posts only (their screens are Collections and Media).

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import json
from typing import Any

from .config import Settings
from .db import connect, site_database

PAGES = (
    "SELECT id, title, slug, status FROM pages WHERE is_item_template = 0"
    " AND (lower(title) LIKE ? ESCAPE '\\' OR lower(slug) LIKE ? ESCAPE '\\') ORDER BY title LIMIT ?"
)
POSTS = (
    'SELECT i.id, i.collection_id, i.slug, i.status, i.published_at, i."values", c.name AS collection'
    " FROM items i JOIN collections c ON c.id = i.collection_id"
    " WHERE lower(COALESCE(json_extract(i.\"values\", '$.title'), json_extract(i.\"values\", '$.name'), i.slug))"
    " LIKE ? ESCAPE '\\' ORDER BY COALESCE(i.published_at, '') DESC LIMIT ?"
)


def _like(q: str) -> str:
    return "%" + q.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _joined(*parts: object) -> str:
    return " · ".join(str(p) for p in parts if p)


def find(
    own: Settings, q: str, user_id: str | None, owner: bool, limit: int = 8, base_path: str = ""
) -> list[dict[str, Any]]:
    q = q.strip()
    if not q:
        return []
    main = connect(own.main_database)
    try:
        sites = main.execute("SELECT id, name FROM sites ORDER BY created_at, id").fetchall()
        roles = {} if owner else {
            r["site_id"]: r["role"]
            for r in main.execute("SELECT site_id, role FROM site_members WHERE user_id = ?", (user_id or "",))
        }  # fmt: skip
    finally:
        main.close()
    many = len(sites) > 1
    like = _like(q)
    found: list[dict[str, Any]] = []
    for site in sites:
        role = "owner" if owner else roles.get(site["id"])
        database = site_database(own, site["id"])
        if role is None or not database.is_file():
            continue
        where = site["name"] if many else ""
        conn = connect(database)
        try:
            if role in ("owner", "manager", "editor"):
                for row in conn.execute(PAGES, (like, like, limit)).fetchall():
                    found.append(
                        {"type": "page", "title": row["title"],
                         "subtitle": _joined(where, "/" + row["slug"].strip("/"), "live" if row["status"] == "published" else "draft"),
                         "link": f"{base_path}/pages/{site['id']}/{row['id']}"}
                    )  # fmt: skip
            for row in conn.execute(POSTS, (like, limit)).fetchall():
                values = json.loads(row["values"] or "{}")
                title = values.get("title") or values.get("name") or row["slug"]
                when = (row["published_at"] or "")[:10] if row["status"] == "published" else "draft"
                found.append(
                    {"type": "post", "title": str(title), "subtitle": _joined(where, row["collection"], when),
                     "link": f"{base_path}/collections/{row['collection_id']}/{row['id']}?site={site['id']}"}
                )  # fmt: skip
        finally:
            conn.close()
    return found[:limit]
