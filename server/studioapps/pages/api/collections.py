"""Collections and their items, and previewing an item page with unsaved changes."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from .. import collections, sites, templates
from ..access import SiteUser, site_access
from ..config import Settings
from ..render.components import Library
from ..render.items import ItemData
from ..render.page import render_page
from .deps import library, settings
from .sites import page_csp

router = APIRouter(tags=["collections"], dependencies=[Depends(site_access)])
Cfg = Annotated[Settings, Depends(settings)]
Lib = Annotated[Library, Depends(library)]


class NewCollection(BaseModel):
    preset: str = Field(max_length=20)
    name: str | None = Field(default=None, max_length=80)
    path: str | None = Field(default=None, max_length=120)


class CollectionChanges(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    path: str | None = Field(default=None, max_length=120)
    sort: str | None = None
    feed: bool | None = None
    fields: list[dict[str, Any]] | None = Field(default=None, max_length=60)


class NewItem(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


class ItemChanges(BaseModel):
    values: dict[str, Any] | None = None
    slug: str | None = Field(default=None, max_length=120)
    status: str | None = None
    published_at: str | None = Field(default=None, max_length=40)
    clear_date: bool = False


@router.get("/sites/{site_id}/collections")
def list_collections(site_id: str, cfg: Cfg) -> list[dict[str, Any]]:
    with sites.site_db(cfg, site_id) as conn:
        return collections.list_collections(conn)


@router.post("/sites/{site_id}/collections", status_code=201)
def create_collection(site_id: str, body: NewCollection, cfg: Cfg, lib: Lib, _: SiteUser) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        placements = {c.id: c.placement for c in templates.site_library(conn, lib).all()}
        return collections.create(conn, body.preset, placements, body.name, body.path)


@router.get("/sites/{site_id}/collections/{collection_id}")
def get_collection(site_id: str, collection_id: str, cfg: Cfg) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        return collections.get(conn, collection_id)


@router.patch("/sites/{site_id}/collections/{collection_id}")
def update_collection(
    site_id: str, collection_id: str, body: CollectionChanges, cfg: Cfg, _: SiteUser
) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        return collections.update(conn, collection_id, body.model_dump(exclude_none=True))


@router.delete("/sites/{site_id}/collections/{collection_id}", status_code=204)
def delete_collection(site_id: str, collection_id: str, cfg: Cfg, _: SiteUser) -> None:
    with sites.site_db(cfg, site_id) as conn:
        collections.delete(conn, collection_id)


@router.get("/sites/{site_id}/collections/{collection_id}/items")
def list_items(site_id: str, collection_id: str, cfg: Cfg) -> list[dict[str, Any]]:
    with sites.site_db(cfg, site_id) as conn:
        return collections.list_items(conn, collection_id)


@router.post("/sites/{site_id}/collections/{collection_id}/items", status_code=201)
def create_item(site_id: str, collection_id: str, body: NewItem, cfg: Cfg, user: SiteUser) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        return collections.create_item(conn, collection_id, body.values, user.id)


@router.get("/sites/{site_id}/items/{item_id}")
def get_item(site_id: str, item_id: str, cfg: Cfg) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        return collections.get_item(conn, item_id)


@router.patch("/sites/{site_id}/items/{item_id}")
def update_item(site_id: str, item_id: str, body: ItemChanges, cfg: Cfg) -> dict[str, Any]:
    changes = body.model_dump(exclude_none=True, exclude={"clear_date"})
    if body.clear_date:
        changes["published_at"] = None
    with sites.site_db(cfg, site_id) as conn:
        return collections.update_item(conn, item_id, changes)


@router.delete("/sites/{site_id}/items/{item_id}", status_code=204)
def delete_item(site_id: str, item_id: str, cfg: Cfg) -> None:
    with sites.site_db(cfg, site_id) as conn:
        collections.delete_item(conn, item_id)


class ItemPreview(BaseModel):
    collection: str
    values: dict[str, Any] = Field(default_factory=dict)
    slug: str = Field(default="preview", max_length=120)
    published_at: str | None = None
    item_id: str = Field(default="preview", max_length=40)


@router.post("/sites/{site_id}/preview/item", response_class=HTMLResponse)
def preview_item(site_id: str, body: ItemPreview, cfg: Cfg, lib: Lib) -> HTMLResponse:
    """An item's page as it would look with these (unsaved) values."""
    data = sites.load_site(cfg, site_id)
    collection = data.collection(body.collection)
    if collection is None or not collection.item_page:
        raise sites.NotFound(body.collection)
    page = sites.page_by_id(data, collection.item_page)
    item = ItemData(body.item_id, body.slug, body.values, "published", body.published_at)
    with sites.site_db(cfg, site_id) as conn:
        site_lib = templates.site_library(conn, lib)
    html = render_page(data, page, sites.load_sections(cfg, site_id, page.id), site_lib, base=f"{cfg.base_path}/site/{site_id}",
                       item=item)  # fmt: skip
    return HTMLResponse(html, headers={"Content-Security-Policy": page_csp(data), "Cache-Control": "no-store"})
