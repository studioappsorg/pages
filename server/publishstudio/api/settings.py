"""Site settings: the theme (owners), site-wide values and navigation, and the owner's own values."""

from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .. import sites
from ..auth import Owner, current_user
from ..config import Settings
from ..db import now, transaction
from ..render.theme import FONT_CHOICES, normalise_theme
from ..site_settings import normalise_globals, normalise_schema
from .deps import settings

router = APIRouter(tags=["settings"], dependencies=[Depends(current_user)])
Cfg = Annotated[Settings, Depends(settings)]


class Body(BaseModel):
    value: Any


def _read(cfg: Settings, site_id: str) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        row = conn.execute("SELECT theme, globals, settings FROM site").fetchone()
    return {k: json.loads(row[k] or "{}") for k in ("theme", "globals", "settings")}


@router.get("/sites/{site_id}/theme")
def get_theme(site_id: str, cfg: Cfg) -> dict[str, Any]:
    return {"theme": normalise_theme(_read(cfg, site_id)["theme"]), "fonts": list(FONT_CHOICES)}


@router.put("/sites/{site_id}/theme")
def put_theme(site_id: str, body: Body, cfg: Cfg, _: Owner) -> dict[str, Any]:
    theme = normalise_theme(body.value)
    with sites.site_db(cfg, site_id) as conn, transaction(conn):
        conn.execute("UPDATE site SET theme = ?, updated_at = ?", (json.dumps(theme), now()))
    return {"theme": theme, "fonts": list(FONT_CHOICES)}


@router.get("/sites/{site_id}/globals")
def get_globals(site_id: str, cfg: Cfg) -> dict[str, Any]:
    data = _read(cfg, site_id)
    return {"globals": data["globals"], "schema": data["settings"].get("globals_schema") or []}


@router.put("/sites/{site_id}/globals")
def put_globals(site_id: str, body: Body, cfg: Cfg) -> dict[str, Any]:
    data = _read(cfg, site_id)
    schema = data["settings"].get("globals_schema") or []
    with sites.site_db(cfg, site_id) as conn:
        page_ids = {r[0] for r in conn.execute("SELECT id FROM pages")}
        values = normalise_globals(body.value, schema, page_ids)
        with transaction(conn):
            conn.execute(
                "UPDATE site SET globals = ?, name = ?, updated_at = ?",
                (json.dumps(values, ensure_ascii=False), values["siteName"], now()),
            )
    with sites.main_db(cfg) as main, transaction(main):
        main.execute("UPDATE sites SET name = ?, updated_at = ? WHERE id = ?", (values["siteName"], now(), site_id))
    return {"globals": values, "schema": schema}


@router.put("/sites/{site_id}/globals/schema")
def put_schema(site_id: str, body: Body, cfg: Cfg, _: Owner) -> dict[str, Any]:
    schema = normalise_schema(body.value)
    data = _read(cfg, site_id)
    settings_json = data["settings"] | {"globals_schema": schema}
    with sites.site_db(cfg, site_id) as conn, transaction(conn):
        conn.execute("UPDATE site SET settings = ?, updated_at = ?", (json.dumps(settings_json), now()))
    return {"globals": data["globals"], "schema": schema}
