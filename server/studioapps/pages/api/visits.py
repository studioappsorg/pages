"""Visits to the published site: counted by Pages as it serves it (visits.py, 0.24), and in detail
for people who accept the site's cookie question (tracking.py, 0.26)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response

from .. import publish, sites, tracking, visits
from ..access import site_access
from ..config import Settings
from ..sites import NotFound
from .deps import settings

router = APIRouter(tags=["visits"], dependencies=[Depends(site_access)])
Cfg = Annotated[Settings, Depends(settings)]


@router.get("/sites/{site_id}/visits")
def site_visits(site_id: str, cfg: Cfg, days: int = 30) -> dict[str, Any]:
    """Day by day for the last 30 days (or 7 to 365), with the top pages."""
    with sites.site_db(cfg, site_id) as conn:
        span = max(7, min(days, 365))
        out = visits.summary(conn, span)
        out["detailed"] = {"on": bool(publish.read_settings(conn)["visitors"].get("detailed")),
                           **tracking.summary(conn, span)}  # fmt: skip
        return out


@router.get("/sites/{site_id}/visits/recent")
def recent_visits(site_id: str, cfg: Cfg, limit: int = 50, before: int | None = None) -> dict[str, Any]:
    """The latest detailed visits, newest first: where from, the address (for 30 days), the
    device, and each page opened with how long it was in view."""
    with sites.site_db(cfg, site_id) as conn:
        found = tracking.recent(conn, limit, before)
    return {"visits": found, "more": len(found) == max(1, min(limit, 200))}


@router.delete("/sites/{site_id}/visitors/{visitor_id}", status_code=204)
def forget_visitor(site_id: str, visitor_id: str, cfg: Cfg) -> Response:
    """Delete everything recorded about one visitor (when they ask)."""
    with sites.site_db(cfg, site_id) as conn:
        if not tracking.forget(conn, visitor_id):
            raise NotFound("visitor")
    return Response(status_code=204)
