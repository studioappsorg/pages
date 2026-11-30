"""Publishing: the settings it uses, publishing the site, its history, and looking at the result."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from .. import publish, sites
from ..auth import Owner, current_user
from ..config import Settings
from ..render.components import Library
from .deps import library, settings

router = APIRouter(tags=["publishing"], dependencies=[Depends(current_user)])
Cfg = Annotated[Settings, Depends(settings)]
Lib = Annotated[Library, Depends(library)]


class Body(BaseModel):
    value: Any


@router.get("/api/v1/sites/{site_id}/publishing")
def get_settings(site_id: str, cfg: Cfg) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        return publish.read_settings(conn)


@router.put("/api/v1/sites/{site_id}/publishing")
def put_settings(site_id: str, body: Body, cfg: Cfg, _: Owner) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        return publish.save_settings(conn, body.value)


@router.post("/api/v1/sites/{site_id}/publish")
def run_publish(site_id: str, cfg: Cfg, lib: Lib, user: Owner) -> dict[str, Any]:
    sites.get_site(cfg, site_id)
    return publish.publish(cfg, site_id, lib, user.name or user.email)


@router.get("/api/v1/sites/{site_id}/publish/history")
def publish_history(site_id: str, cfg: Cfg) -> list[dict[str, Any]]:
    with sites.site_db(cfg, site_id) as conn:
        return publish.history(conn)


@router.get("/published/{site_id}/{path:path}", include_in_schema=False)
def published_file(site_id: str, path: str, cfg: Cfg) -> Response:
    """The published files, as a web server would serve them (folders give their index.html; a
    missing address gives 404.html)."""
    try:
        root = publish.public_dir(cfg, site_id).resolve()
    except ValueError as exc:
        raise HTTPException(404) from exc
    target = (root / path).resolve()
    if not target.is_relative_to(root):
        raise HTTPException(404)
    if target.is_dir():
        target = target / "index.html"
    if target.is_file() and not target.name.startswith("."):
        return FileResponse(target, headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"})
    missing = root / "404.html"
    if missing.is_file():
        return FileResponse(missing, status_code=404)
    raise HTTPException(404, "Not published yet.")
