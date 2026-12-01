"""Hooks (0.20): Settings → Hooks, where a site's managers say what to tell other programs."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from .. import hooks, sites, templates
from ..access import site_access
from ..config import Settings
from ..render.components import Library
from .deps import library, settings

router = APIRouter(tags=["hooks"], dependencies=[Depends(site_access)])
Cfg = Annotated[Settings, Depends(settings)]
Lib = Annotated[Library, Depends(library)]


def _presets(cfg: Settings, site_id: str, lib: Library) -> list[dict[str, Any]]:
    """Hooks the site's packs offer, ready to fill in."""
    with sites.site_db(cfg, site_id) as conn:
        on = templates.site_packs(conn, lib)
    return [{**h, "pack": p.name} for p in on for h in p.hooks]


@router.get("/sites/{site_id}/hooks")
def list_hooks(site_id: str, cfg: Cfg, lib: Lib) -> dict[str, Any]:
    presets = _presets(cfg, site_id, lib)
    with sites.site_db(cfg, site_id) as conn:
        found = hooks.listing(conn, {p["id"]: p["name"] for p in presets})
    return {"hooks": found, "presets": presets, "events": list(hooks.EVENTS)}


class HookIn(BaseModel):
    id: str | None = Field(default=None, max_length=40)
    name: str = Field(default="", max_length=80)
    event: str = Field(max_length=20)
    url: str = Field(max_length=500)
    secret: str | None = Field(default=None, max_length=200)
    active: bool = True
    preset: str | None = Field(default=None, max_length=120)


class Hooks(BaseModel):
    hooks: list[HookIn] = Field(max_length=hooks.MAX_HOOKS)


@router.put("/sites/{site_id}/hooks")
def save_hooks(site_id: str, body: Hooks, cfg: Cfg) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        return {"hooks": hooks.save(conn, cfg.data_dir, [h.model_dump() for h in body.hooks])}


class TryHook(BaseModel):
    id: str = Field(max_length=40)


@router.post("/sites/{site_id}/hooks/try")
def try_hook(site_id: str, body: TryHook, cfg: Cfg) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        return hooks.try_hook(conn, body.id)
