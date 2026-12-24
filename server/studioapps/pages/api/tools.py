"""Show advanced tools: each person's switch, at the bottom of the Manage menu (0.40, tools.py)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from .. import sites, tools
from ..access import SiteUser
from ..auth import SignedIn
from ..config import Settings
from ..db import transaction
from .deps import settings

router = APIRouter(tags=["tools"])
Cfg = Annotated[Settings, Depends(settings)]


class Advanced(BaseModel):
    advanced: bool


@router.get("/sites/{site_id}/tools")
def get_tools(site_id: str, cfg: Cfg, user: SiteUser, request: Request) -> Advanced:
    """Whether to show you the advanced tools on this site: as you chose, or as the site uses them."""
    sites.get_site(cfg, site_id)
    with sites.main_db(cfg) as main:
        chosen = tools.choice(main, user.id)
    if chosen is not None:
        return Advanced(advanced=chosen)
    with sites.site_db(cfg, site_id) as conn:
        return Advanced(advanced=tools.in_use(conn, own_sections=bool(request.app.state.library.packs)))


@router.put("/me/tools")
def put_tools(body: Advanced, cfg: Cfg, user: SignedIn) -> Advanced:
    with sites.main_db(cfg) as main, transaction(main):
        tools.choose(main, user.id, body.advanced)
    return body
