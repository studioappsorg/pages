"""Studio Apps on a site: connecting Forms and Campaign, and listing what can be embedded."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import integrations, shop, sites
from ..access import SiteUser, site_access
from ..config import Settings
from ..render.components import Library
from .deps import library, settings

router = APIRouter(tags=["integrations"], dependencies=[Depends(site_access)])
Cfg = Annotated[Settings, Depends(settings)]
Lib = Annotated[Library, Depends(library)]


class Connection(BaseModel):
    url: str = Field(default="", max_length=300)
    key: str | None = Field(default=None, max_length=500)
    """None keeps the saved key."""


def _app(app: str) -> str:
    if app not in integrations.APPS:
        raise HTTPException(404, "No such app")
    return app


@router.get("/sites/{site_id}/integrations")
def get_integrations(site_id: str, cfg: Cfg) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        return integrations.public_view(conn)


@router.put("/sites/{site_id}/integrations/{app}")
def put_integration(site_id: str, app: str, body: Connection, cfg: Cfg, lib: Lib, _: SiteUser) -> dict[str, Any]:
    """Save the address and key, then check them straight away."""
    with sites.site_db(cfg, site_id) as conn:
        saved = integrations.save(conn, _app(app), body.url, body.key)
        if not saved["connected"]:
            return saved
        checked = integrations.check(conn, app)
    return _joined(cfg, site_id, lib, app, checked)


def _joined(cfg: Settings, site_id: str, lib: Library, app: str, checked: dict[str, Any]) -> dict[str, Any]:
    """Shop has more to do once its key works: its products, pages and the site's look."""
    if app != "shop" or not (checked.get("check") or {}).get("ok"):
        return checked
    try:
        return checked | {"shop": shop.connect(cfg, site_id, lib)}
    except integrations.AppError as exc:
        return checked | {"check": checked["check"] | {"ok": False, "message": exc.message}}


@router.post("/sites/{site_id}/integrations/{app}/check")
def check_integration(site_id: str, app: str, cfg: Cfg, lib: Lib, _: SiteUser) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        checked = integrations.check(conn, _app(app))
    return _joined(cfg, site_id, lib, app, checked)


class ShopChoice(BaseModel):
    cart: bool


@router.get("/sites/{site_id}/shop")
def get_shop(site_id: str, cfg: Cfg) -> dict[str, Any]:
    """How the site's shop is set up, and its products by name, for choosing some."""
    copy = shop.copy_of(cfg, site_id)
    listed = [
        {"id": p["id"], "name": p.get("name") or "", "price": p.get("price_text") or "", "category": p.get("category") or "",
         "picture": (p.get("pictures") or [{}])[0].get("small", "")}
        for p in copy.get("products") or []
    ]  # fmt: skip
    return shop.view(cfg, site_id) | {"list": listed, "categories": copy.get("categories") or []}


@router.put("/sites/{site_id}/shop")
def put_shop(site_id: str, body: ShopChoice, cfg: Cfg, _: SiteUser) -> dict[str, Any]:
    return shop.save_cart(cfg, site_id, body.cart)


@router.get("/sites/{site_id}/integrations/forms/forms")
def studio_forms(site_id: str, cfg: Cfg) -> list[dict[str, Any]]:
    with sites.site_db(cfg, site_id) as conn:
        try:
            return integrations.forms(conn)
        except integrations.AppError as exc:
            raise HTTPException(exc.status, exc.message) from None


@router.get("/sites/{site_id}/integrations/campaign/lists")
def campaign_lists(site_id: str, cfg: Cfg) -> list[dict[str, Any]]:
    with sites.site_db(cfg, site_id) as conn:
        try:
            return integrations.lists(conn)
        except integrations.AppError as exc:
            raise HTTPException(exc.status, exc.message) from None
