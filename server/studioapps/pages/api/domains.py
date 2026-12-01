"""A site's own domain: set it, check its DNS, and see whether the server's Caddy serves it."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from .. import domains, sites
from ..access import SiteUser, site_access
from ..config import Settings
from .deps import settings

router = APIRouter(tags=["domains"], dependencies=[Depends(site_access)])
Cfg = Annotated[Settings, Depends(settings)]


class DomainBody(BaseModel):
    domain: str = Field(max_length=300)
    redirectOther: bool = True


@router.get("/sites/{site_id}/domain")
def get_domain(site_id: str, cfg: Cfg) -> dict[str, Any]:
    with sites.main_db(cfg) as conn:
        return domains.info(cfg, conn, site_id)


@router.put("/sites/{site_id}/domain")
def put_domain(site_id: str, body: DomainBody, cfg: Cfg, _: SiteUser) -> dict[str, Any]:
    with sites.main_db(cfg) as conn:
        return domains.set_domain(cfg, conn, site_id, body.domain, body.redirectOther)


@router.delete("/sites/{site_id}/domain")
def delete_domain(site_id: str, cfg: Cfg, _: SiteUser) -> dict[str, Any]:
    with sites.main_db(cfg) as conn:
        return domains.clear_domain(cfg, conn, site_id)


@router.post("/sites/{site_id}/domain/check")
def check_domain(site_id: str, cfg: Cfg, _: SiteUser) -> dict[str, Any]:
    with sites.main_db(cfg) as conn:
        current = domains.info(cfg, conn, site_id)
    if not current["domain"]:
        return {"ok": False, "names": [], "serverIps": list(cfg.server_ips)}
    return domains.check_dns(cfg, current["domain"], current["other"])
