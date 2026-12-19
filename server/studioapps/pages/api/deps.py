"""Things every route needs: the settings and the component library."""

from __future__ import annotations

from fastapi import Request

from ..config import Settings
from ..render.components import Library


def settings(request: Request) -> Settings:
    """The app's settings; behind StudioHub, those of the account the request is for."""
    value: Settings = getattr(request.state, "settings", None) or request.app.state.settings
    return value


def library(request: Request) -> Library:
    """The sections this request can use. Behind StudioHub each account has its own (its own packs)."""
    core: Library = request.app.state.library
    account: Settings | None = getattr(request.state, "settings", None)
    if account is None or account is request.app.state.settings:
        return core
    from ..libraries import for_account

    return for_account(core, account)
