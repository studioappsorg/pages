"""How the signed-in person likes Pages to look, on its own install (0.38, looks.py). Behind
StudioHub these answer 409: Appearance is the hub's."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .. import looks, sites
from ..auth import SignedIn
from ..config import Settings
from ..db import transaction
from .auth import alone
from .deps import settings

router = APIRouter(prefix="/me/look", tags=["looks"], dependencies=[Depends(alone)])
Cfg = Annotated[Settings, Depends(settings)]


class Mode(BaseModel):
    mode: Literal["light", "dark"]


@router.get("")
def get_look(cfg: Cfg, me: SignedIn) -> dict[str, Any]:
    """Your look (null: the standard one)."""
    with sites.main_db(cfg) as conn:
        return {"look": looks.get(conn, me.id)}


@router.put("")
def put_look(body: looks.Look, cfg: Cfg, me: SignedIn) -> dict[str, Any]:
    with sites.main_db(cfg) as conn:
        with transaction(conn):
            looks.save(conn, me.id, body)
        return {"look": looks.get(conn, me.id)}


@router.patch("")
def patch_look(body: Mode, cfg: Cfg, me: SignedIn) -> dict[str, Any]:
    """Just light or dark, from the top bar."""
    with sites.main_db(cfg) as conn:
        with transaction(conn):
            looks.save_mode(conn, me.id, body.mode)
        return {"look": looks.get(conn, me.id)}


@router.delete("", status_code=204)
def delete_look(cfg: Cfg, me: SignedIn) -> None:
    with sites.main_db(cfg) as conn, transaction(conn):
        looks.clear(conn, me.id)
