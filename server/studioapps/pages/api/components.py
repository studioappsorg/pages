"""The component palette, the built-in icons, the Google Fonts catalogue and the known script libraries."""

from __future__ import annotations

import gzip
import json
from functools import cache
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, Response

from .. import fonts
from ..access import site_access
from ..config import Settings
from ..render.components import Library
from ..render.elements import icon_data
from ..render.scripts import library_summaries
from ..render.webfonts import catalogue
from .deps import library, settings

router = APIRouter(tags=["components"], dependencies=[Depends(site_access)])
Lib = Annotated[Library, Depends(library)]


@router.get("/components")
def list_components(lib: Lib) -> list[dict[str, Any]]:
    return [c.summary() for c in lib.all()]


@router.get("/components/{group}/{name}")
def get_component(group: str, name: str, lib: Lib) -> dict[str, Any]:
    component = lib.get(f"{group}/{name}")
    if component is None:
        raise HTTPException(404, "No such component")
    return component.summary() | {"html": component.html, "css": component.css}


@cache
def _packed(name: str) -> tuple[bytes, bytes]:
    """A large, unchanging answer as JSON, plain and gzipped (made once)."""
    if name == "icons":
        data = icon_data()
        lucide, brands = data["lucide"], data["brands"]
        payload: dict[str, Any] = {
            "icons": lucide["icons"],
            "tags": {**lucide["tags"], **brands["tags"]},
            "brands": {n: [b["viewBox"], b["shapes"]] for n, b in brands["icons"].items()},
            "labels": brands["labels"],
        }
    else:
        payload = {"fonts": catalogue()}
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()
    return raw, gzip.compress(raw, 6)


def _json(request: Request, name: str) -> Response:
    raw, packed = _packed(name)
    headers = {"Cache-Control": "private, max-age=3600", "Vary": "Accept-Encoding"}
    if "gzip" in request.headers.get("accept-encoding", ""):
        return Response(packed, media_type="application/json", headers={**headers, "Content-Encoding": "gzip"})
    return Response(raw, media_type="application/json", headers=headers)


@router.get("/icons")
def list_icons(request: Request) -> Response:
    """The built-in icons for the picker: Lucide's shapes, the brand icons (viewBox and shapes), and
    everyone's search words. The picker draws them. About 1.5 MB, 0.3 MB gzipped."""
    return _json(request, "icons")


@router.get("/fonts")
def list_fonts(request: Request) -> Response:
    """Every Google font (for the Brand screen's picker)."""
    return _json(request, "fonts")


@router.get("/fonts/{font_id}/sample.woff2")
def font_sample(font_id: str, cfg: Annotated[Settings, Depends(settings)]) -> FileResponse:
    """A font's regular Latin file, so the picker can show it. Served from this install, which
    downloads it once, so the browser never asks a font service."""
    try:
        path = fonts.sample(cfg, font_id)
    except fonts.FontError as exc:
        raise HTTPException(404, str(exc)) from exc
    return FileResponse(path, media_type="font/woff2", headers={"Cache-Control": "private, max-age=604800"})


@router.get("/libraries")
def list_libraries(lib: Lib) -> list[dict[str, Any]]:
    """The known script libraries sections may use."""
    return library_summaries(lib.libraries)
