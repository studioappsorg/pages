"""The component palette, the built-in icons and the known script libraries."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from ..auth import current_user
from ..render.components import Library
from ..render.elements import icon_svg, icons
from ..render.scripts import library_summaries
from .deps import library

router = APIRouter(tags=["components"], dependencies=[Depends(current_user)])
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


@router.get("/icons")
def list_icons() -> dict[str, str]:
    """The built-in icons by name, as SVG (for the icon picker)."""
    return {name: icon_svg(name) for name in icons()}


@router.get("/libraries")
def list_libraries(lib: Lib) -> list[dict[str, Any]]:
    """The known script libraries sections may use."""
    return library_summaries(lib.libraries)
