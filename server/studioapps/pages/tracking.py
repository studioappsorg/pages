"""
Pages ·
server/studioapps/pages/tracking.py

Detailed visits, for sites that turn them on (Settings → Publishing) and only for people who
accept the site's cookie banner (render/visits.js). The cookieless counts in visits.py go on for
everyone; this adds, per visit: where from (roughly, see geo.py), the address for 30 days, the
browser and device, the site they came from, each page they opened and how long they stayed.

- `ps_consent` (set by the banner, readable by the script): "yes" or "no". Nothing is recorded
  without "yes", or when the browser sends Global Privacy Control (Sec-GPC: 1).
- `ps_vid` (set here, HttpOnly): a random id telling one visitor's visits apart. Deleted when
  they decline.

A visit is one visitor's pages until they've been away 30 minutes. Addresses are blanked after 30
days; visits and visitors are deleted after 400.

Copyright (c) 2026 Gavin Melhuish
MIT License; see LICENSE in the project root.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import re
import secrets
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from .db import transaction
from .visits import _page, counts

CONSENT = "ps_consent"
VISITOR = "ps_vid"
VISITOR_DAYS = 180
GAP = timedelta(minutes=30)
IP_DAYS = 30
KEEP_DAYS = 400
MAX_SECONDS = 4 * 3600  # a page left open overnight isn't four hours' reading
MAX_PAGES = 500
_VID = re.compile(r"^[A-Za-z0-9_-]{22}$")

Locate = Callable[[str], dict[str, str]]


def stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


# --------------------------------------------------------------------------- the browser


def device(user_agent: str) -> dict[str, str]:
    """Browser, system and kind of device, from the user agent. Good enough for a summary."""
    ua = user_agent
    if "Edg/" in ua or "EdgA/" in ua or "EdgiOS/" in ua:
        browser = "Edge"
    elif "OPR/" in ua or "Opera" in ua:
        browser = "Opera"
    elif "SamsungBrowser/" in ua:
        browser = "Samsung Internet"
    elif "Firefox/" in ua or "FxiOS/" in ua:
        browser = "Firefox"
    elif "Chrome/" in ua or "CriOS/" in ua:
        browser = "Chrome"
    elif "Safari/" in ua:
        browser = "Safari"
    else:
        browser = "Other"
    if "iPad" in ua:
        system, kind = "iPadOS", "tablet"
    elif "iPhone" in ua or "iPod" in ua:
        system, kind = "iOS", "mobile"
    elif "Android" in ua:
        system, kind = "Android", "mobile" if "Mobile" in ua else "tablet"
    elif "Windows" in ua:
        system, kind = "Windows", "desktop"
    elif "CrOS" in ua:
        system, kind = "ChromeOS", "desktop"
    elif "Mac OS X" in ua or "Macintosh" in ua:
        system, kind = "macOS", "desktop"
    elif "Linux" in ua:
        system, kind = "Linux", "desktop"
    else:
        system, kind = "Other", "desktop"
    return {"browser": browser, "os": system, "device": kind}


def referrer_host(referrer: str, own_host: str) -> str:
    """The other site a visitor came from (its host), or "" for none or this site."""
    try:
        parts = urlsplit(referrer)
    except ValueError:
        return ""
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("http", "https") or not host:
        return ""
    if host == own_host or host.removeprefix("www.") == own_host.removeprefix("www."):
        return ""
    return host[:200]


# --------------------------------------------------------------------------- recording


def upkeep(conn: sqlite3.Connection, moment: datetime | None = None) -> None:
    """Blank addresses older than 30 days and delete visits older than 400; once a day."""
    at = moment or datetime.now(UTC)
    day = at.date().isoformat()
    if conn.execute("SELECT 1 FROM visitor_upkeep WHERE day = ?", (day,)).fetchone():
        return
    with transaction(conn):
        conn.execute("DELETE FROM visitor_upkeep")
        conn.execute("INSERT INTO visitor_upkeep (day) VALUES (?)", (day,))
        conn.execute(
            "UPDATE visitor_visits SET ip = NULL WHERE ip IS NOT NULL AND started_at < ?",
            (stamp(at - timedelta(days=IP_DAYS)),),
        )
        old = stamp(at - timedelta(days=KEEP_DAYS))
        conn.execute("DELETE FROM visitor_visits WHERE started_at < ?", (old,))
        conn.execute("DELETE FROM visitors WHERE last_seen < ?", (old,))


def new_visitor_id() -> str:
    return secrets.token_urlsafe(16)[:22]


def hit(
    conn: sqlite3.Connection,
    visitor_id: str,
    *,
    path: str,
    title: str,
    referrer: str,
    host: str,
    address: str,
    user_agent: str,
    locate: Locate,
    moment: datetime | None = None,
) -> tuple[str, int] | None:
    """A page opened by a visitor who accepted. Returns (their visitor id, the page view's id), or
    None when it isn't recorded (a robot, or too many pages in one visit). The id is new when
    `visitor_id` is missing or unknown."""
    if not counts(user_agent):
        return None
    at = moment or datetime.now(UTC)
    now = stamp(at)
    upkeep(conn, at)
    with transaction(conn):
        known = (
            bool(_VID.match(visitor_id))
            and conn.execute("SELECT 1 FROM visitors WHERE id = ?", (visitor_id,)).fetchone()
        )
        if not known:
            visitor_id = new_visitor_id()
            conn.execute("INSERT INTO visitors (id, first_seen, last_seen) VALUES (?, ?, ?)", (visitor_id, now, now))
        visit = conn.execute(
            "SELECT id, started_at, pages FROM visitor_visits WHERE visitor_id = ? AND last_at >= ?"
            " ORDER BY last_at DESC LIMIT 1",
            (visitor_id, stamp(at - GAP)),
        ).fetchone()
        page = _page(path)[:300]
        if visit is None:
            place = locate(address)
            kind = device(user_agent)
            visit_id = conn.execute(
                "INSERT INTO visitor_visits (visitor_id, started_at, last_at, ip, country_code, country, region,"
                " city, browser, os, device, referrer, landing) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    visitor_id,
                    now,
                    now,
                    address[:45] or None,
                    place.get("country_code", ""),
                    place.get("country", ""),
                    place.get("region", ""),
                    place.get("city", ""),
                    kind["browser"],
                    kind["os"],
                    kind["device"],
                    referrer_host(referrer, host),
                    page,
                ),
            ).lastrowid
            conn.execute("UPDATE visitors SET visits = visits + 1 WHERE id = ?", (visitor_id,))
        elif visit["pages"] >= MAX_PAGES:
            return None
        else:
            visit_id = visit["id"]
        assert visit_id is not None
        conn.execute("UPDATE visitor_visits SET last_at = ?, pages = pages + 1 WHERE id = ?", (now, visit_id))
        conn.execute("UPDATE visitors SET last_seen = ? WHERE id = ?", (now, visitor_id))
        view = conn.execute(
            "INSERT INTO visitor_views (visit_id, path, title, at) VALUES (?, ?, ?, ?)",
            (visit_id, page, " ".join(title.split())[:200], now),
        ).lastrowid
    assert view is not None
    return visitor_id, view


def leave(conn: sqlite3.Connection, visitor_id: str, view_id: int, seconds: float) -> bool:
    """How long a page was in view (sent as the visitor leaves it). Only their own pages count."""
    if not _VID.match(visitor_id):
        return False
    secs = int(max(0, min(seconds, MAX_SECONDS)))
    with transaction(conn):
        row = conn.execute(
            "SELECT w.at, v.id AS visit_id, v.started_at FROM visitor_views w"
            " JOIN visitor_visits v ON v.id = w.visit_id WHERE w.id = ? AND v.visitor_id = ?",
            (view_id, visitor_id),
        ).fetchone()
        if row is None:
            return False
        conn.execute("UPDATE visitor_views SET seconds = MAX(seconds, ?) WHERE id = ?", (secs, view_id))
        through = int((_parse(row["at"]) - _parse(row["started_at"])).total_seconds()) + secs
        conn.execute("UPDATE visitor_visits SET seconds = MAX(seconds, ?) WHERE id = ?", (through, row["visit_id"]))
    return True


def forget(conn: sqlite3.Connection, visitor_id: str) -> bool:
    """Delete a visitor and everything recorded about them."""
    with transaction(conn):
        return conn.execute("DELETE FROM visitors WHERE id = ?", (visitor_id,)).rowcount > 0


# --------------------------------------------------------------------------- reading


def _visit(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "visitor": row["visitor_id"],
        "startedAt": row["started_at"],
        "seconds": row["seconds"],
        "pages": row["pages"],
        "ip": row["ip"],
        "countryCode": row["country_code"],
        "country": row["country"],
        "region": row["region"],
        "city": row["city"],
        "browser": row["browser"],
        "os": row["os"],
        "device": row["device"],
        "referrer": row["referrer"],
        "landing": row["landing"],
        "returning": row["first_seen"] < row["started_at"],
    }


def recent(conn: sqlite3.Connection, limit: int = 50, before: int | None = None) -> list[dict[str, Any]]:
    """The latest visits, newest first, each with the pages opened in order."""
    upkeep(conn)
    rows = conn.execute(
        "SELECT v.*, p.first_seen FROM visitor_visits v JOIN visitors p ON p.id = v.visitor_id"
        " WHERE (? IS NULL OR v.id < ?) ORDER BY v.id DESC LIMIT ?",
        (before, before, max(1, min(limit, 200))),
    ).fetchall()
    out = [_visit(r) for r in rows]
    if out:
        marks = ",".join("?" * len(out))
        views: dict[int, list[dict[str, Any]]] = {}
        for w in conn.execute(
            f"SELECT visit_id, path, title, at, seconds FROM visitor_views WHERE visit_id IN ({marks}) ORDER BY at, id",
            [v["id"] for v in out],
        ):
            views.setdefault(w["visit_id"], []).append(
                {"path": w["path"], "title": w["title"], "at": w["at"], "seconds": w["seconds"]}
            )
        for v in out:
            v["journey"] = views.get(v["id"], [])
    return out


def _top(conn: sqlite3.Connection, column: str, since: str, limit: int = 8) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"SELECT {column} AS name, COUNT(*) AS visits FROM visitor_visits"
        f" WHERE started_at >= ? AND {column} != '' GROUP BY {column} ORDER BY visits DESC, name LIMIT ?",
        (since, limit),
    ).fetchall()
    return [{"name": r["name"], "visits": r["visits"]} for r in rows]


def summary(conn: sqlite3.Connection, days: int = 30, moment: datetime | None = None) -> dict[str, Any]:
    """Totals for the last `days` days of detailed visits: visits, visitors, time and pages per
    visit, and where people came from."""
    at = moment or datetime.now(UTC)
    since = stamp(at - timedelta(days=days))
    totals = conn.execute(
        "SELECT COUNT(*) AS visits, COUNT(DISTINCT visitor_id) AS visitors, AVG(seconds) AS seconds,"
        " AVG(pages) AS pages FROM visitor_visits WHERE started_at >= ?",
        (since,),
    ).fetchone()
    places = conn.execute(
        "SELECT country, region, city, COUNT(*) AS visits FROM visitor_visits WHERE started_at >= ? AND city != ''"
        " GROUP BY country, region, city ORDER BY visits DESC, city LIMIT 8",
        (since,),
    ).fetchall()
    return {
        "visits": totals["visits"],
        "visitors": totals["visitors"],
        "averageSeconds": round(totals["seconds"] or 0),
        "pagesPerVisit": round(totals["pages"] or 0, 1),
        "countries": _top(conn, "country", since),
        "cities": [
            {"name": ", ".join(p for p in (r["city"], r["region"], r["country"]) if p), "visits": r["visits"]}
            for r in places
        ],
        "referrers": _top(conn, "referrer", since),
        "devices": _top(conn, "device", since, 3),
        "browsers": _top(conn, "browser", since, 6),
    }
