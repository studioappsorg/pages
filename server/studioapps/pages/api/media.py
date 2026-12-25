"""The media library: upload, list, alt text, delete. And saved sections (presets)."""

from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from .. import media, sites, templates
from ..access import site_access
from ..config import Settings
from ..db import now, transaction
from ..ids import new_id
from ..render.components import Library
from .deps import library, settings

router = APIRouter(tags=["media"], dependencies=[Depends(site_access)])
Cfg = Annotated[Settings, Depends(settings)]
Lib = Annotated[Library, Depends(library)]


@router.get("/sites/{site_id}/media")
def list_media(site_id: str, cfg: Cfg) -> list[dict[str, Any]]:
    with sites.site_db(cfg, site_id) as conn:
        return media.list_media(conn)


@router.post("/sites/{site_id}/media", status_code=201)
async def upload(
    site_id: str, cfg: Cfg, file: UploadFile, alt: Annotated[str, Form()] = "", folder: Annotated[str, Form()] = ""
) -> dict[str, Any]:
    sites.get_site(cfg, site_id)
    if folder:
        with sites.site_db(cfg, site_id) as conn:
            media.get_folder(conn, folder)
    data = await file.read(media.MAX_FILE + 1)
    try:
        stored = media.store_any(sites.media_dir(cfg, site_id), file.filename or "image", data)
    except media.MediaError as exc:
        raise HTTPException(422, str(exc)) from exc
    with sites.site_db(cfg, site_id) as conn:
        media.add(conn, stored, file.filename or "image", alt, folder)
        return media.get(conn, stored.id)


class MediaChanges(BaseModel):
    alt: str | None = Field(default=None, max_length=300)
    name: str | None = Field(default=None, max_length=120)
    folder: str | None = Field(default=None, max_length=40)
    """A folder's id, or "" for the top of the library."""


@router.patch("/sites/{site_id}/media/{media_id}")
def update_media(site_id: str, media_id: str, body: MediaChanges, cfg: Cfg) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        return media.update(conn, media_id, body.alt, body.name, body.folder)


@router.get("/sites/{site_id}/media/{media_id}/usage")
def media_usage(site_id: str, media_id: str, cfg: Cfg) -> list[dict[str, str]]:
    with sites.site_db(cfg, site_id) as conn:
        return media.usage(conn, media.get(conn, media_id)["path"])


@router.delete("/sites/{site_id}/media/{media_id}", status_code=204)
def delete_media(site_id: str, media_id: str, cfg: Cfg) -> None:
    with sites.site_db(cfg, site_id) as conn:
        media.delete(conn, sites.media_dir(cfg, site_id), media_id)


# --------------------------------------------------------------------------- dark versions


class DarkImage(BaseModel):
    image: str = Field(min_length=1, max_length=2100)
    dark: str = Field(default="", max_length=2100)
    """The image to show in dark mode, or "" for none."""


@router.get("/sites/{site_id}/dark-images")
def dark_images(site_id: str, cfg: Cfg) -> dict[str, str]:
    with sites.site_db(cfg, site_id) as conn:
        return media.dark_images(conn)


@router.put("/sites/{site_id}/dark-images")
def set_dark_image(site_id: str, body: DarkImage, cfg: Cfg) -> dict[str, str]:
    with sites.site_db(cfg, site_id) as conn:
        try:
            media.set_dark_image(conn, body.image, body.dark)
        except media.MediaError as exc:
            raise HTTPException(422, str(exc)) from exc
        return media.dark_images(conn)


# --------------------------------------------------------------------------- folders


class NewFolder(BaseModel):
    name: str = Field(max_length=200)
    parent: str | None = Field(default=None, max_length=40)


class FolderChanges(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    parent: str | None = Field(default=None, max_length=40)
    """The folder to move it into, or "" for the top of the library."""


@router.get("/sites/{site_id}/media-folders")
def list_folders(site_id: str, cfg: Cfg) -> list[dict[str, Any]]:
    with sites.site_db(cfg, site_id) as conn:
        return media.list_folders(conn)


@router.post("/sites/{site_id}/media-folders", status_code=201)
def create_folder(site_id: str, body: NewFolder, cfg: Cfg) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        try:
            return media.create_folder(conn, body.name, body.parent)
        except media.MediaError as exc:
            raise HTTPException(422, str(exc)) from exc


@router.patch("/sites/{site_id}/media-folders/{folder_id}")
def update_folder(site_id: str, folder_id: str, body: FolderChanges, cfg: Cfg) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        try:
            return media.update_folder(conn, folder_id, body.name, body.parent)
        except media.MediaError as exc:
            raise HTTPException(422, str(exc)) from exc


@router.delete("/sites/{site_id}/media-folders/{folder_id}", status_code=204)
def delete_folder(site_id: str, folder_id: str, cfg: Cfg) -> None:
    with sites.site_db(cfg, site_id) as conn:
        media.delete_folder(conn, folder_id)


# --------------------------------------------------------------------------- presets


class NewPreset(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    component: str = Field(max_length=80)
    values: dict[str, Any] = Field(default_factory=dict)
    variant: str | None = Field(default=None, max_length=40)


def _preset(row: Any) -> dict[str, Any]:
    return {"id": row["id"], "name": row["name"], "component": row["component_id"],
            "values": json.loads(row["values"] or "{}"), "variant": row["variant"]}  # fmt: skip


@router.get("/sites/{site_id}/presets")
def list_presets(site_id: str, cfg: Cfg) -> list[dict[str, Any]]:
    with sites.site_db(cfg, site_id) as conn:
        return [_preset(r) for r in conn.execute("SELECT * FROM presets ORDER BY name COLLATE NOCASE")]


@router.post("/sites/{site_id}/presets", status_code=201)
def create_preset(site_id: str, body: NewPreset, cfg: Cfg, lib: Lib) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        component = templates.site_library(conn, lib).get(body.component)
    if component is None:
        raise HTTPException(422, f"There's no component called {body.component}.")
    if body.variant and body.variant not in component.variants:
        raise HTTPException(422, f"{component.name} has no variant called {body.variant}.")
    text = json.dumps(body.values, ensure_ascii=False)
    if len(text.encode()) > 256 * 1024:
        raise HTTPException(422, "That section holds too much to save.")
    preset_id = new_id("pre")
    with sites.site_db(cfg, site_id) as conn:
        with transaction(conn):
            conn.execute(
                'INSERT INTO presets (id, name, component_id, "values", variant, created_at) VALUES (?, ?, ?, ?, ?, ?)',
                (preset_id, body.name.strip(), component.id, text, body.variant or None, now()),
            )
        return _preset(conn.execute("SELECT * FROM presets WHERE id = ?", (preset_id,)).fetchone())


@router.delete("/sites/{site_id}/presets/{preset_id}", status_code=204)
def delete_preset(site_id: str, preset_id: str, cfg: Cfg) -> None:
    with sites.site_db(cfg, site_id) as conn, transaction(conn):
        if conn.execute("DELETE FROM presets WHERE id = ?", (preset_id,)).rowcount == 0:
            raise sites.NotFound(preset_id)
