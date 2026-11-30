"""Things every route needs: the settings and the component library."""

from __future__ import annotations

from fastapi import Request

from ..config import Settings
from ..render.components import Library


def settings(request: Request) -> Settings:
    value: Settings = request.app.state.settings
    return value


def library(request: Request) -> Library:
    value: Library = request.app.state.library
    return value
