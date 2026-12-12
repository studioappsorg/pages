"""The Demo module's sample business (StudioHub README, "Demo accounts").

StudioHub's Demo module sends Pages a document (format 1, studioappsorg/demo docs/formats/pages.md):
a site as a template document (studiosite/1), who on the staff may edit it, and six months of
visits. `load` checks the template exactly as an uploaded one is checked, makes the site from it,
gives the staff their roles, writes the visits and publishes the site.

An account counts as empty while it holds nothing but Pages' own sample site, untouched; that
sample is removed when the demo loads.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from .access import ROLES
from .config import Settings
from .db import connect, site_database, site_folder, transaction
from .sites import SAMPLE_TEMPLATE, create_from_template_folder, list_sites, main_db
from .templates import Report, read_template, template_folder

FORMAT = 1


class DemoError(ValueError):
    """The document isn't one Pages can load."""


def _sample(settings: Settings, site: dict[str, Any]) -> bool:
    """Pages' own sample site, as it was made: nobody has published or changed it."""
    path = site_database(settings, site["id"])
    if not path.exists():
        return False
    conn = connect(path)
    try:
        row = conn.execute("SELECT template_id FROM site").fetchone()
        if row is None or row["template_id"] != SAMPLE_TEMPLATE:
            return False
        return conn.execute("SELECT 1 FROM revisions LIMIT 1").fetchone() is None
    finally:
        conn.close()


def is_empty(settings: Settings) -> bool:
    return all(_sample(settings, s) for s in list_sites(settings))


def clear(settings: Settings, *, samples_only: bool = False) -> None:
    """Every site the account has (or only Pages' untouched sample), folders and all."""
    for site in list_sites(settings):
        if samples_only and not _sample(settings, site):
            continue
        with main_db(settings) as main, transaction(main):
            main.execute("DELETE FROM sites WHERE id = ?", (site["id"],))
        shutil.rmtree(site_folder(settings, site["id"]), ignore_errors=True)


def _stage(settings: Settings, template: dict[str, Any], assets_from: str) -> Path:
    """A folder like an unpacked template: template.json, and the starter's screenshot and assets."""
    folder = settings.data_dir / ".demo-staging"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    if assets_from:
        try:
            starter = template_folder(settings, assets_from)
        except LookupError as exc:
            raise DemoError(f"No template {assets_from!r} to take the look from") from exc
        if (starter / "assets").is_dir():
            shutil.copytree(starter / "assets", folder / "assets")
        for name in ("screenshot.webp", "screenshot.png", "screenshot.jpg"):
            if (starter / name).is_file():
                shutil.copyfile(starter / name, folder / name)
                break
    (folder / "template.json").write_text(json.dumps(template), encoding="utf-8")
    return folder


def _visits(conn: sqlite3.Connection, visits: dict[str, Any]) -> int:
    for day in visits.get("days", []):
        conn.execute(
            "INSERT INTO visit_days (day, views, visitors) VALUES (?, ?, ?)",
            (day["day"], int(day["views"]), int(day["visitors"])),
        )
        for path, views in (day.get("pages") or {}).items():
            conn.execute("INSERT INTO visit_pages (day, path, views) VALUES (?, ?, ?)", (day["day"], path, int(views)))
    # Each visitor first (their visits refer to them), then the visits and the pages they opened.
    listed = [v for v in visits.get("visits", []) if v.get("views")]
    seen: dict[str, dict[str, Any]] = {}
    for visit in listed:
        last = visit["views"][-1]["at"]
        who = seen.setdefault(visit["visitor"], {"first": visit["started_at"], "last": last, "visits": 0})
        who["first"], who["last"] = min(who["first"], visit["started_at"]), max(who["last"], last)
        who["visits"] += 1
    for key, who in seen.items():
        conn.execute(
            "INSERT INTO visitors (id, first_seen, last_seen, visits) VALUES (?, ?, ?, ?)",
            (f"demo-{key}", who["first"], who["last"], who["visits"]),
        )
    for visit in listed:
        views = visit["views"]
        seconds = sum(int(v.get("seconds", 0)) for v in views)
        cursor = conn.execute(
            "INSERT INTO visitor_visits (visitor_id, started_at, last_at, seconds, pages, ip, country_code, country,"
            " region, city, browser, os, device, referrer, landing) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (f"demo-{visit['visitor']}", visit["started_at"], views[-1]["at"], seconds, len(views), visit.get("ip"),
             visit.get("country_code", ""), visit.get("country", ""), visit.get("region", ""), visit.get("city", ""),
             visit.get("browser", ""), visit.get("os", ""), visit.get("device", ""), visit.get("referrer", ""),
             views[0]["path"]),
        )  # fmt: skip
        for v in views:
            conn.execute(
                "INSERT INTO visitor_views (visit_id, path, title, at, seconds) VALUES (?, ?, ?, ?, ?)",
                (cursor.lastrowid, v["path"], v.get("title", ""), v["at"], int(v.get("seconds", 0))),
            )
    return len(listed)


def load(settings: Settings, core: Any, body: dict[str, Any]) -> dict[str, Any]:
    """Make the sample site. The caller has checked the account is empty, or cleared it."""
    from .hub import upsert_user
    from .publish import publish, read_settings, save_settings

    if body.get("format") != FORMAT:
        raise DemoError(f"Pages loads format {FORMAT}, not {body.get('format')!r}")
    records = body.get("records") or {}
    site = records.get("site") or {}
    if not isinstance(site.get("template"), dict):
        raise DemoError("The document has no site")
    clear(settings, samples_only=True)

    folder = _stage(settings, site["template"], str(site.get("assets_from") or ""))
    try:
        report = Report()
        clean, _components = read_template(folder, core, report)
        if report.errors:
            raise DemoError("; ".join(report.errors))
        (folder / "template.json").write_text(json.dumps(clean), encoding="utf-8")
        site_id = create_from_template_folder(settings, folder)
    finally:
        shutil.rmtree(folder, ignore_errors=True)

    # The staff who sign in, and their role on the site.
    people: dict[str, str] = body.get("people") or {}
    staff = {s["key"]: s for s in records.get("staff", [])}
    given = 0
    with main_db(settings) as main, transaction(main):
        for member in site.get("members", []):
            hub_id, person = people.get(member["person"]), staff.get(member["person"])
            if not hub_id or person is None:
                continue
            if member["role"] not in ROLES:
                raise DemoError(f"{member['role']!r} isn't a site role")
            user_id = upsert_user(main, hub_id, person["email"], person["name"], "user")
            main.execute(
                "INSERT OR REPLACE INTO site_members (site_id, user_id, role, added_at)"
                " VALUES (?, ?, ?, strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))",
                (site_id, user_id, member["role"]),
            )
            given += 1

    conn = connect(site_database(settings, site_id))
    try:
        with transaction(conn):
            visits = _visits(conn, records.get("visits") or {})
        if visits:  # the detailed visits only show while they're switched on
            current = read_settings(conn)
            save_settings(conn, {**current, "visitors": {**current["visitors"], "detailed": True}})
    finally:
        conn.close()

    published = publish(settings, site_id, core, "Demo")["pages"] if site.get("publish") else 0
    pages = len(clean["pages"])
    items = sum(len(c.get("items", [])) for c in clean["collections"])
    return {
        "ids": {"site": site_id},
        "counts": {"pages": pages, "posts": items, "visits": visits, "members": given, "published": published},
        "warnings": report.warnings,
    }
