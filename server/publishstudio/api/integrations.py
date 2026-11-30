"""Studio Apps on a site: connecting FormStudio and MailStudio, and listing what can be embedded."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import integrations, sites
from ..auth import Owner, current_user
from ..config import Settings
from .deps import settings

router = APIRouter(tags=["integrations"], dependencies=[Depends(current_user)])
Cfg = Annotated[Settings, Depends(settings)]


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
def put_integration(site_id: str, app: str, body: Connection, cfg: Cfg, _: Owner) -> dict[str, Any]:
    """Save the address and key, then check them straight away."""
    with sites.site_db(cfg, site_id) as conn:
        saved = integrations.save(conn, _app(app), body.url, body.key)
        return integrations.check(conn, app) if saved["connected"] else saved


@router.post("/sites/{site_id}/integrations/{app}/check")
def check_integration(site_id: str, app: str, cfg: Cfg, _: Owner) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        return integrations.check(conn, _app(app))


@router.get("/sites/{site_id}/integrations/formstudio/forms")
def formstudio_forms(site_id: str, cfg: Cfg) -> list[dict[str, Any]]:
    with sites.site_db(cfg, site_id) as conn:
        try:
            return integrations.forms(conn)
        except integrations.AppError as exc:
            raise HTTPException(exc.status, exc.message) from None


@router.get("/sites/{site_id}/integrations/mailstudio/lists")
def mailstudio_lists(site_id: str, cfg: Cfg) -> list[dict[str, Any]]:
    with sites.site_db(cfg, site_id) as conn:
        try:
            return integrations.lists(conn)
        except integrations.AppError as exc:
            raise HTTPException(exc.status, exc.message) from None
