"""Redirects (0.19): list them, add your own (an old site's addresses, say), remove them."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .. import redirects, sites
from ..access import site_access
from ..config import Settings
from ..db import transaction
from .deps import settings

router = APIRouter(tags=["redirects"], dependencies=[Depends(site_access)])
Cfg = Annotated[Settings, Depends(settings)]


def _taken(cfg: Settings, site_id: str) -> set[str]:
    """Addresses a page or item uses now."""
    data = sites.load_site(cfg, site_id)
    found = {p.slug for p in data.pages if not p.item_template}
    found |= {c.item_url(i) for c in data.collections for i in c.items}
    return found


@router.get("/sites/{site_id}/redirects")
def list_redirects(site_id: str, cfg: Cfg) -> list[dict[str, Any]]:
    taken = _taken(cfg, site_id)
    with sites.site_db(cfg, site_id) as conn:
        return redirects.listing(conn, taken)


class NewRedirect(BaseModel):
    from_path: str = Field(alias="from", max_length=300)
    to: str = Field(max_length=500)


@router.post("/sites/{site_id}/redirects", status_code=201)
def add_redirect(site_id: str, body: NewRedirect, cfg: Cfg) -> dict[str, Any]:
    try:
        old, new = redirects.clean_path(body.from_path), redirects.clean_target(body.to)
    except redirects.RedirectError as exc:
        raise HTTPException(422, str(exc)) from exc
    if old == "/":
        raise HTTPException(422, "The home page can't redirect.")
    if old == new:
        raise HTTPException(422, "A redirect needs to go somewhere else.")
    with sites.site_db(cfg, site_id) as conn, transaction(conn):
        redirects.add(conn, old, new, "manual")
    return {"from": old, "to": new, "shadowed": old in _taken(cfg, site_id)}


@router.delete("/sites/{site_id}/redirects", status_code=204)
def remove_redirect(site_id: str, cfg: Cfg, from_path: Annotated[str, Query(alias="from", max_length=300)]) -> Response:
    try:
        with sites.site_db(cfg, site_id) as conn, transaction(conn):
            gone = redirects.remove(conn, from_path)
    except redirects.RedirectError as exc:
        raise HTTPException(422, str(exc)) from exc
    if not gone:
        raise HTTPException(404)
    return Response(status_code=204)
