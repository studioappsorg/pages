"""Site settings: the brand (theme; owners), site-wide values and navigation, and the owner's own values."""

from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel

from .. import fonts, sites
from ..access import SiteUser, site_access
from ..config import Settings
from ..db import now, transaction
from ..render.brand import PRESETS
from ..render.theme import FONT_CHOICES, brand_report, normalise_theme
from ..site_settings import normalise_globals, normalise_schema
from .deps import settings

router = APIRouter(tags=["settings"], dependencies=[Depends(site_access)])
Cfg = Annotated[Settings, Depends(settings)]


class Body(BaseModel):
    value: Any


def _read(cfg: Settings, site_id: str) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        row = conn.execute("SELECT theme, globals, settings FROM site").fetchone()
    return {k: json.loads(row[k] or "{}") for k in ("theme", "globals", "settings")}


def _theme_answer(theme: dict[str, Any], warnings: list[str] | None = None) -> dict[str, Any]:
    answer = {"theme": theme, "fonts": list(FONT_CHOICES), "presets": list(PRESETS), **brand_report(theme)}
    return answer | ({"warnings": warnings} if warnings else {})


@router.get("/sites/{site_id}/theme")
def get_theme(site_id: str, cfg: Cfg) -> dict[str, Any]:
    return _theme_answer(normalise_theme(_read(cfg, site_id)["theme"]))


@router.put("/sites/{site_id}/theme")
def put_theme(site_id: str, body: Body, cfg: Cfg, _: SiteUser) -> dict[str, Any]:
    before = _read(cfg, site_id)["theme"]
    theme, warnings = fonts.settle(cfg, site_id, body.value if isinstance(body.value, dict) else {}, before)
    with sites.site_db(cfg, site_id) as conn, transaction(conn):
        conn.execute("UPDATE site SET theme = ?, updated_at = ?", (json.dumps(theme), now()))
    fonts.tidy(cfg, site_id, theme)
    return _theme_answer(theme, warnings)


class FontChoice(BaseModel):
    family: str


@router.post("/sites/{site_id}/fonts")
def add_google_font(site_id: str, body: FontChoice, cfg: Cfg) -> dict[str, Any]:
    """Download a Google font for the brand being edited: its files go in the site's fonts, and
    the answer is the entries to add to the brand's `fontFiles` (saved with the brand)."""
    _read(cfg, site_id)  # the site exists
    try:
        return {"files": fonts.add_google(cfg, site_id, body.family)}
    except fonts.FontError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/sites/{site_id}/fonts/upload")
async def upload_font(site_id: str, cfg: Cfg, file: UploadFile) -> dict[str, Any]:
    """The brand's own font: checked, converted to WOFF2 and kept with the site's fonts."""
    _read(cfg, site_id)
    data = await file.read(fonts.MAX_FONT + 1)
    try:
        return {"file": fonts.add_upload(cfg, site_id, file.filename or "font", data)}
    except fonts.FontError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/sites/{site_id}/theme/check")
def check_theme(site_id: str, body: Body, cfg: Cfg) -> dict[str, Any]:
    """A brand being edited, not saved: its colours in both modes (dark made from light unless
    adjusted) and the contrast checks that fail, with fixes."""
    _read(cfg, site_id)  # the site exists
    return _theme_answer(normalise_theme(body.value))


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
def put_schema(site_id: str, body: Body, cfg: Cfg, _: SiteUser) -> dict[str, Any]:
    schema = normalise_schema(body.value)
    data = _read(cfg, site_id)
    settings_json = data["settings"] | {"globals_schema": schema}
    with sites.site_db(cfg, site_id) as conn, transaction(conn):
        conn.execute("UPDATE site SET settings = ?, updated_at = ?", (json.dumps(settings_json), now()))
    return {"globals": data["globals"], "schema": schema}
