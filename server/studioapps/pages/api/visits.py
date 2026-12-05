"""Visits to the published site, counted by Pages as it serves it (visits.py, 0.24)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from .. import sites, visits
from ..access import site_access
from ..config import Settings
from .deps import settings

router = APIRouter(tags=["visits"], dependencies=[Depends(site_access)])
Cfg = Annotated[Settings, Depends(settings)]


@router.get("/sites/{site_id}/visits")
def site_visits(site_id: str, cfg: Cfg, days: int = 30) -> dict[str, Any]:
    """Day by day for the last 30 days (or 7 to 365), with the top pages."""
    with sites.site_db(cfg, site_id) as conn:
        return visits.summary(conn, max(7, min(days, 365)))
