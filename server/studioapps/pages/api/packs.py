"""Section packs (installed for the whole install, on or off per site) and exporting sections."""

from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from .. import packs, sites, templates
from ..access import SiteUser, site_access
from ..auth import Owner
from ..config import Settings
from ..db import now, transaction
from ..render.components import Library
from .deps import library, settings

router = APIRouter(tags=["packs"], dependencies=[Depends(site_access)])
Cfg = Annotated[Settings, Depends(settings)]
Lib = Annotated[Library, Depends(library)]


def _problem(exc: packs.PackProblem) -> JSONResponse:
    return JSONResponse(
        {"type": "about:blank", "title": "Can't install this pack", "status": 422,
         "detail": str(exc), "report": exc.report.as_dict()},
        status_code=422,
    )  # fmt: skip


def _site_sections(cfg: Settings) -> dict[str, list[tuple[str, str | None]]]:
    out: dict[str, list[tuple[str, str | None]]] = {}
    for site in sites.list_sites(cfg):
        with sites.site_db(cfg, site["id"]) as conn:
            out[site["name"]] = [(r[0], r[1]) for r in conn.execute("SELECT component_id, variant FROM sections")]
    return out


@router.get("/packs")
def list_packs(cfg: Cfg, lib: Lib) -> list[dict[str, Any]]:
    """Installed packs, with how many sections in each site use them."""
    used = _site_sections(cfg)
    return [
        p.summary() | {"used": {name: n for name, sections in used.items() if (n := packs.uses(p, sections))}}
        for p in lib.packs.values()
    ]


@router.post("/packs/upload", response_model=None)
async def upload_pack(
    cfg: Cfg, lib: Lib, _: Owner, file: Annotated[UploadFile, File()]
) -> dict[str, Any] | JSONResponse:
    """Check a pack and keep it waiting for review: what it adds, what was left out and why, and
    which layouts run scripts (installed only if approved)."""
    data = await file.read(templates.MAX_ZIP + 1)
    try:
        return packs.review_upload(cfg, data, lib)
    except packs.PackProblem as exc:
        return _problem(exc)


class InstallBody(BaseModel):
    approve_scripts: bool = False


@router.post("/packs/pending/{token}/install", response_model=None)
def install_pack(token: str, body: InstallBody, cfg: Cfg, lib: Lib, _: Owner) -> dict[str, Any] | JSONResponse:
    try:
        return packs.install_pending(cfg, token, lib, approve_scripts=body.approve_scripts).summary()
    except FileNotFoundError:
        raise HTTPException(404, "That upload has expired; upload the pack again.") from None
    except packs.PackProblem as exc:
        return _problem(exc)


@router.delete("/packs/pending/{token}", status_code=204)
def discard_pack(token: str, cfg: Cfg, _: Owner) -> None:
    packs.discard_pending(cfg, token)


@router.delete("/packs/{pack_id}", status_code=204)
def remove_pack(pack_id: str, cfg: Cfg, lib: Lib, _: Owner) -> None:
    """Remove a pack. Sections using its layouts go back to their type's first layout; sections of
    its own types stop showing until it's installed again (their content is kept)."""
    try:
        packs.remove_pack(cfg, lib, pack_id)
    except FileNotFoundError:
        raise HTTPException(404, "No such pack") from None


# --------------------------------------------------------------------------- per site


def _site_settings(cfg: Settings, site_id: str) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        row = conn.execute("SELECT settings FROM site").fetchone()
    return dict(json.loads(row[0] or "{}"))


@router.get("/sites/{site_id}/packs")
def site_packs(site_id: str, cfg: Cfg, lib: Lib) -> list[dict[str, Any]]:
    off = set(_site_settings(cfg, site_id).get("packs_off") or [])
    return [{"id": p.id, "name": p.name, "on": p.id not in off} for p in lib.packs.values()]


class OnOff(BaseModel):
    on: bool


@router.put("/sites/{site_id}/packs/{pack_id}")
def set_site_pack(site_id: str, pack_id: str, body: OnOff, cfg: Cfg, lib: Lib, _: SiteUser) -> dict[str, Any]:
    if pack_id not in lib.packs:
        raise HTTPException(404, "No such pack")
    data = _site_settings(cfg, site_id)
    off = [p for p in (data.get("packs_off") or []) if p != pack_id and p in lib.packs]
    if not body.on:
        off.append(pack_id)
    data["packs_off"] = sorted(off)
    with sites.site_db(cfg, site_id) as conn, transaction(conn):
        conn.execute("UPDATE site SET settings = ?, updated_at = ?", (json.dumps(data), now()))
    return {"id": pack_id, "on": body.on}


@router.get("/sites/{site_id}/library/export")
def export_section(
    site_id: str, cfg: Cfg, lib: Lib,
    type_id: Annotated[str, Query(alias="type", max_length=80)],
    variation: Annotated[str | None, Query(max_length=40)] = None,
) -> Response:  # fmt: skip
    """A section type, or one of its layouts, as a pack to change and upload again (or share)."""
    with sites.site_db(cfg, site_id) as conn:
        component = templates.site_library(conn, lib).get(type_id)
    if component is None:
        raise HTTPException(404, "No such section type")
    try:
        name, data = packs.export_pack(component, variation)
    except KeyError:
        raise HTTPException(404, "No such layout") from None
    return Response(
        data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )
