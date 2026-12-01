"""People (0.20): the install's people (owners) and who works on each site (owners, managers)."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .. import people, sites
from ..access import SiteUser, role_of, site_access
from ..auth import Owner, SignedIn
from ..config import Settings
from .deps import settings

router = APIRouter(tags=["people"], dependencies=[Depends(site_access)])
Cfg = Annotated[Settings, Depends(settings)]


def _manages_a_site(cfg: Settings, user_id: str) -> bool:
    with sites.main_db(cfg) as conn:
        return bool(
            conn.execute("SELECT 1 FROM site_members WHERE user_id = ? AND role = 'manager'", (user_id,)).fetchone()
        )


@router.get("/people")
def list_people(cfg: Cfg, user: SignedIn) -> list[dict[str, Any]]:
    """Everyone, for owners; for a site's managers, the names to give their site to (no more)."""
    if not user.is_owner and not _manages_a_site(cfg, user.id):
        raise HTTPException(403, "Only owners and site managers can see who's here.")
    with sites.main_db(cfg) as conn:
        everyone = people.listing(conn)
    if user.is_owner:
        return everyone
    return [{"id": p["id"], "name": p["name"], "email": p["email"], "role": p["role"]} for p in everyone if p["active"]]


class NewPerson(BaseModel):
    email: str = Field(max_length=200)
    name: str = Field(default="", max_length=120)
    password: str = Field(max_length=200)
    role: Literal["owner", "user"] = "user"


@router.post("/people", status_code=201)
def add_person(body: NewPerson, cfg: Cfg, _: Owner) -> dict[str, Any]:
    if cfg.hub:
        raise HTTPException(409, "People come from StudioHub. Add them there.")
    with sites.main_db(cfg) as conn:
        return people.add(conn, body.email, body.name, body.password, body.role)


class PersonChanges(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    role: Literal["owner", "user"] | None = None
    password: str | None = Field(default=None, max_length=200)


@router.patch("/people/{user_id}")
def change_person(user_id: str, body: PersonChanges, cfg: Cfg, me: Owner) -> dict[str, Any]:
    changes = body.model_dump(exclude_none=True)
    if cfg.hub and changes.keys() & {"role", "password"}:
        raise HTTPException(409, "Roles and passwords come from StudioHub. Change them there.")
    with sites.main_db(cfg) as conn:
        return people.change(conn, user_id, changes, me=me.id)


@router.delete("/people/{user_id}", status_code=204)
def remove_person(user_id: str, cfg: Cfg, me: Owner) -> None:
    if cfg.hub:
        raise HTTPException(409, "People come from StudioHub. Remove their access there.")
    with sites.main_db(cfg) as conn:
        people.remove(conn, user_id, me=me.id)


# --------------------------------------------------------------------------- one site


@router.get("/sites/{site_id}/members")
def site_members(site_id: str, cfg: Cfg, request: Request) -> dict[str, Any]:
    sites.get_site(cfg, site_id)
    with sites.main_db(cfg) as conn:
        return {"members": people.members(conn, site_id), "you": role_of(request)}


class Membership(BaseModel):
    role: Literal["manager", "editor", "author"]


@router.put("/sites/{site_id}/members/{user_id}")
def give_site(site_id: str, user_id: str, body: Membership, cfg: Cfg, _: SiteUser) -> dict[str, Any]:
    sites.get_site(cfg, site_id)
    with sites.main_db(cfg) as conn:
        return {"members": people.give(conn, site_id, user_id, body.role)}


@router.delete("/sites/{site_id}/members/{user_id}")
def take_site_away(site_id: str, user_id: str, cfg: Cfg, me: SiteUser) -> dict[str, Any]:
    if user_id == me.id:
        raise HTTPException(409, "You can't take your own access away. Ask another manager or an owner.")
    with sites.main_db(cfg) as conn:
        return {"members": people.take_away(conn, site_id, user_id)}
