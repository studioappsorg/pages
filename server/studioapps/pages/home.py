"""
Pages ·
server/studioapps/pages/home.py

What StudioHub's Home shows from Pages (StudioHub design §7, contract 2): figures for an
account's sites (visits are counted as Pages serves them: visits.py), and visitors' messages
waiting to be read. Messages are for the people who may read them on a site: owners, and the
site's managers and editors (authors can't).

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

from .config import Settings
from .db import connect, site_database

STATS: list[dict[str, Any]] = [
    {"id": "visits_week", "label": "Visits this week", "format": "number", "link": "/settings/visits"},
    {"id": "messages_week", "label": "Messages this week", "format": "number", "link": "/messages"},
    {"id": "unread_messages", "label": "Unread messages", "format": "number", "link": "/messages"},
    {"id": "live_pages", "label": "Pages live", "format": "number", "link": "/pages"},
    {"id": "sites", "label": "Sites", "format": "number", "link": "/pages"},
]
READERS = ("manager", "editor")


def _sites(own: Settings, main: sqlite3.Connection) -> list[sqlite3.Row]:
    return [s for s in main.execute("SELECT id, name FROM sites ORDER BY created_at, id").fetchall()
            if site_database(own, s["id"]).is_file()]  # fmt: skip


def stats(own: Settings, at: datetime | None = None) -> dict[str, int]:
    week = ((at or datetime.now(UTC)) - timedelta(days=7)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    totals = {"visits_week": 0, "messages_week": 0, "unread_messages": 0, "live_pages": 0, "sites": 0}
    since = ((at or datetime.now(UTC)) - timedelta(days=6)).date().isoformat()
    main = connect(own.main_database)
    try:
        sites = _sites(own, main)
    finally:
        main.close()
    for site in sites:
        conn = connect(site_database(own, site["id"]))
        try:
            totals["sites"] += 1
            totals["visits_week"] += conn.execute(
                "SELECT COALESCE(SUM(visitors), 0) FROM visit_days WHERE day >= ?", (since,)
            ).fetchone()[0]
            totals["messages_week"] += conn.execute(
                "SELECT COUNT(*) FROM messages WHERE received_at >= ?", (week,)
            ).fetchone()[0]
            totals["unread_messages"] += conn.execute("SELECT COUNT(*) FROM messages WHERE read = 0").fetchone()[0]
            totals["live_pages"] += conn.execute(
                "SELECT COUNT(*) FROM pages WHERE status = 'published' AND is_item_template = 0"
            ).fetchone()[0]
        finally:
            conn.close()
    return totals


def attention(own: Settings, user_id: str | None, owner: bool, base_path: str = "") -> list[dict[str, Any]]:
    """Unread messages, site by site, on the sites this person may read them."""
    main = connect(own.main_database)
    try:
        sites = _sites(own, main)
        if not owner:
            mine = {r["site_id"] for r in main.execute(
                f"SELECT site_id FROM site_members WHERE user_id = ? AND role IN {READERS}", (user_id or "",)
            )}  # fmt: skip
            sites = [s for s in sites if s["id"] in mine]
    finally:
        main.close()
    many = len(sites) > 1
    items = []
    for site in sites:
        conn = connect(site_database(own, site["id"]))
        try:
            unread = conn.execute("SELECT COUNT(*) FROM messages WHERE read = 0").fetchone()[0]
        finally:
            conn.close()
        if unread:
            items.append({
                "key": f"unread-{site['id']}",
                "text": f"{unread} unread message{'s' if unread != 1 else ''}" + (f" on {site['name']}" if many else ""),
                "count": unread, "level": "normal",
                "link": f"{base_path}/messages?site={site['id']}",
            })  # fmt: skip
    return items
