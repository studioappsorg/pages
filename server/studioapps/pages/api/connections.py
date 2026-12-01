"""Settings → Connections: the APIs a site's sections may call, and how its pages may use them."""

from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .. import connections, sites
from ..access import SiteUser, site_access
from ..config import Settings
from ..db import now, transaction
from .deps import settings

router = APIRouter(tags=["connections"], dependencies=[Depends(site_access)])
Cfg = Annotated[Settings, Depends(settings)]

REFRESH = ("off", "hourly", "daily")


class Body(BaseModel):
    value: Any


@router.get("/sites/{site_id}/connections")
def list_connections(site_id: str, cfg: Cfg) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        found = [c.summary() for c in connections.list_connections(conn)]
        options = api_options(conn)
    return {"connections": found, **options}


@router.post("/sites/{site_id}/connections", status_code=201)
def add_connection(site_id: str, body: Body, cfg: Cfg, _: SiteUser) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        return connections.save_connection(conn, cfg.data_dir, body.value).summary()


@router.put("/sites/{site_id}/connections/{name}")
def change_connection(site_id: str, name: str, body: Body, cfg: Cfg, _: SiteUser) -> dict[str, Any]:
    with sites.site_db(cfg, site_id) as conn:
        return connections.save_connection(conn, cfg.data_dir, body.value, name=name).summary()


@router.delete("/sites/{site_id}/connections/{name}", status_code=204)
def remove_connection(site_id: str, name: str, cfg: Cfg, _: SiteUser) -> None:
    with sites.site_db(cfg, site_id) as conn:
        connections.delete_connection(conn, name)


class TryBody(BaseModel):
    path: str = Field(max_length=300)
    query: str = Field(default="", max_length=2000)


@router.post("/sites/{site_id}/connections/{name}/try")
def try_connection(site_id: str, name: str, body: TryBody, cfg: Cfg, _: SiteUser) -> dict[str, Any]:
    """Make a call as a section would, and show the answer (the key never appears in it)."""
    with sites.site_db(cfg, site_id) as conn:
        try:
            status, data, ctype = connections.call(
                conn, cfg.data_dir, site_id, name, body.path, body.query, private_ok=not cfg.hub
            )
        except connections.CallError as exc:
            return {"ok": False, "status": exc.status, "error": exc.message}
    text = data[:20_000].decode("utf-8", errors="replace")
    return {"ok": status < 400, "status": status, "type": ctype, "body": text, "truncated": len(data) > 20_000}


# --------------------------------------------------------------------------- page options


def api_options(conn: Any) -> dict[str, Any]:
    raw = json.loads(conn.execute("SELECT settings FROM site").fetchone()[0] or "{}")
    api = raw.get("api") if isinstance(raw.get("api"), dict) else {}
    return {"fetchOrigins": list(api.get("fetchOrigins") or []), "refresh": api.get("refresh") or "off"}


def _origin(value: Any) -> str:
    import urllib.parse

    parts = urllib.parse.urlsplit(str(value).strip())
    if parts.scheme != "https" or not parts.hostname or parts.path not in ("", "/") or parts.query or parts.username:
        raise HTTPException(422, f"{value!r} isn't an https:// address (just the site, like https://api.example.com).")
    return f"https://{parts.netloc.lower()}"


@router.put("/sites/{site_id}/connections-options")
def set_options(site_id: str, body: Body, cfg: Cfg, _: SiteUser) -> dict[str, Any]:
    """Addresses sections' scripts may reach directly (public APIs), and how often the site
    republishes to refresh what it shows from APIs."""
    value = body.value if isinstance(body.value, dict) else {}
    origins = sorted({_origin(o) for o in value.get("fetchOrigins") or [] if str(o).strip()})[:20]
    refresh = str(value.get("refresh", "off"))
    if refresh not in REFRESH:
        raise HTTPException(422, f"Refresh must be one of: {', '.join(REFRESH)}.")
    with sites.site_db(cfg, site_id) as conn, transaction(conn):
        raw = json.loads(conn.execute("SELECT settings FROM site").fetchone()[0] or "{}")
        raw["api"] = {"fetchOrigins": origins, "refresh": refresh}
        conn.execute("UPDATE site SET settings = ?, updated_at = ?", (json.dumps(raw), now()))
    return {"fetchOrigins": origins, "refresh": refresh}
