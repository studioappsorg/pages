"""Republishing on a schedule, so sections filled from APIs stay current (Settings → Connections:
*Refresh* hourly or daily). A site is refreshed only if it has been published before; publishing is
incremental, so pages whose content didn't change aren't rewritten."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

from . import sites
from .config import Settings
from .publish import publish
from .render.components import Library

log = logging.getLogger("studioapps.pages.refresh")
INTERVALS = {"hourly": 3600, "daily": 86_400}
CHECK_EVERY = 300  # seconds between looks


def due_sites(settings: Settings, at: datetime | None = None) -> list[str]:
    at = at or datetime.now(UTC)
    due = []
    for site in sites.list_sites(settings):
        try:
            with sites.site_db(settings, site["id"]) as conn:
                raw: dict[str, Any] = json.loads(conn.execute("SELECT settings FROM site").fetchone()[0] or "{}")
        except (sites.NotFound, ValueError):
            continue
        every = INTERVALS.get(str((raw.get("api") or {}).get("refresh") or "off"))
        history = raw.get("publishHistory") or []
        if not every or not history:
            continue
        last = datetime.fromisoformat(
            str(history[0].get("finished_at") or history[0]["started_at"]).replace("Z", "+00:00")
        )
        if (at - last).total_seconds() >= every:
            due.append(site["id"])
    return due


def refresh_due(settings: Settings, library: Library) -> list[str]:
    done = []
    for site_id in due_sites(settings):
        try:
            publish(settings, site_id, library, "schedule")
            done.append(site_id)
        except Exception:
            log.exception("Scheduled publish of %s failed", site_id)
    if done:
        log.info("Republished on schedule: %s", ", ".join(done))
    return done
