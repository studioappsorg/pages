"""
Pages ·
server/studioapps/pages/visits.py

Visits to published sites, counted by Pages as it serves them (sitehost.py): pages opened, and
how many different people opened them, day by day. No cookies, no script, and nobody's address
is kept: a visitor is recognised for one day only, by a hash of their address and browser with a
salt that changes daily, and the day's hashes and salt are deleted once it's over. Robots that say
so in their user agent aren't counted. Kept 400 days.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import hashlib
import logging
import re
import secrets
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from .db import connect, transaction

log = logging.getLogger("pages")

KEEP_DAYS = 400
ROBOTS = re.compile(
    r"bot|crawl|spider|slurp|fetch|preview|monitor|uptime|headless|lighthouse|curl|wget|python-|go-http|java/|okhttp",
    re.IGNORECASE,
)
_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="visits")


def counts(user_agent: str) -> bool:
    return bool(user_agent) and not ROBOTS.search(user_agent)


def _page(path: str) -> str:
    clean = "/" + path.strip("/")
    return clean if clean == "/" else clean + "/"


def record(database: Path, path: str, address: str, user_agent: str, at: datetime | None = None) -> None:
    """Count one page opened. Call off the request (see later())."""
    if not counts(user_agent):
        return
    moment = at or datetime.now(UTC)
    day = moment.date().isoformat()
    conn = connect(database)
    try:
        with transaction(conn):
            row = conn.execute("SELECT salt FROM visit_salt WHERE day = ?", (day,)).fetchone()
            if row is None:
                salt = secrets.token_hex(16)
                conn.execute("DELETE FROM visit_salt WHERE day < ?", (day,))
                conn.execute("DELETE FROM visit_seen WHERE day < ?", (day,))
                conn.execute(
                    "DELETE FROM visit_days WHERE day < ?", ((moment.date() - timedelta(days=KEEP_DAYS)).isoformat(),)
                )
                conn.execute(
                    "DELETE FROM visit_pages WHERE day < ?", ((moment.date() - timedelta(days=KEEP_DAYS)).isoformat(),)
                )
                conn.execute("INSERT INTO visit_salt (day, salt) VALUES (?, ?)", (day, salt))
            else:
                salt = row["salt"]
            visitor = hashlib.sha256(f"{salt}|{address}|{user_agent}".encode()).hexdigest()
            new = conn.execute("INSERT OR IGNORE INTO visit_seen (day, hash) VALUES (?, ?)", (day, visitor)).rowcount
            conn.execute(
                "INSERT INTO visit_days (day, views, visitors) VALUES (?, 1, ?)"
                " ON CONFLICT (day) DO UPDATE SET views = views + 1, visitors = visitors + excluded.visitors",
                (day, new),
            )
            conn.execute(
                "INSERT INTO visit_pages (day, path, views) VALUES (?, ?, 1)"
                " ON CONFLICT (day, path) DO UPDATE SET views = views + 1",
                (day, _page(path)[:300]),
            )
    finally:
        conn.close()


def later(database: Path, path: str, address: str, user_agent: str) -> None:
    """Count it in the background, so the visitor never waits for the count."""

    def run() -> None:
        try:
            record(database, path, address, user_agent)
        except sqlite3.Error:
            log.warning("Couldn't count a visit to %s", path, exc_info=True)

    _pool.submit(run)


def summary(conn: sqlite3.Connection, days: int = 30, today: date | None = None) -> dict[str, Any]:
    """Day by day for the last `days` days, the totals for 7 and `days` days, and the top pages."""
    end = today or datetime.now(UTC).date()
    start = end - timedelta(days=days - 1)
    found = {
        r["day"]: (r["views"], r["visitors"])
        for r in conn.execute("SELECT * FROM visit_days WHERE day >= ?", (start.isoformat(),)).fetchall()
    }
    series = []
    for n in range(days):
        day = (start + timedelta(days=n)).isoformat()
        views, visitors = found.get(day, (0, 0))
        series.append({"day": day, "views": views, "visitors": visitors})
    week = series[-7:]
    top = conn.execute(
        "SELECT path, SUM(views) AS views FROM visit_pages WHERE day >= ? GROUP BY path ORDER BY views DESC, path LIMIT 10",
        (start.isoformat(),),
    ).fetchall()
    return {
        "days": series,
        "week": {"views": sum(d["views"] for d in week), "visitors": sum(d["visitors"] for d in week)},
        "month": {"views": sum(d["views"] for d in series), "visitors": sum(d["visitors"] for d in series)},
        "top": [{"path": r["path"], "views": r["views"]} for r in top],
    }
