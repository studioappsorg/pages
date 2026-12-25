"""Application factory."""

from __future__ import annotations

import asyncio
import logging
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import anyio
from fastapi import APIRouter, FastAPI

from . import __version__, devsite, errors, frame, own_sections, refresh, shop, web
from . import hooks as hooks_module
from .api import auth as auth_api
from .api import (
    builder,
    collections,
    components,
    connections,
    domains,
    history,
    hooks,
    integrations,
    looks,
    media,
    messages,
    owner,
    packs,
    people,
    publishing,
    redirects,
    signin,
    sites,
    system,
    templates,
    tools,
    visits,
    visual,
)
from .api import settings as settings_api
from .auth import LoginThrottle
from .config import Settings
from .db import migrate
from .packs import load_packs
from .render.components import Library, core_library
from .sitehost import PublishedSites
from .sites import seed_sample
from .templates import register_starters

log = logging.getLogger("pages")


async def _refresher(settings: Settings, library: Library) -> None:
    """Republish sites whose APIs should be refreshed (Settings → Connections → Refresh)."""
    while True:
        await asyncio.sleep(refresh.CHECK_EVERY)
        try:
            await anyio.to_thread.run_sync(refresh.refresh_due, settings, library)
            await anyio.to_thread.run_sync(shop.refresh_due, settings, library)
        except Exception:
            log.exception("Scheduled refresh failed")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    # Behind StudioHub other accounts' apps share the server: hooks can't reach its private addresses.
    hooks_module.PRIVATE_OK = not settings.hub
    # Behind StudioHub: publishing and messages are told to the hub for its activity feed.
    hooks_module.HUB = (
        (settings.hub_url, settings.app_credential, settings.base_path)
        if settings.hub and settings.hub_url and settings.app_credential
        else None
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        applied = migrate(settings)
        if applied:
            log.info("Applied migrations: %s", ", ".join(applied))
        updated = register_starters(settings, app.state.library)
        if updated:
            log.info("Installed starter templates: %s", ", ".join(updated))
        created = seed_sample(settings)
        if created:
            log.info("Created a sample site (%s) from the Product site starter", created)
        frame.settle_all(settings, app.state.library)
        task = None if settings.hub else asyncio.create_task(_refresher(settings, app.state.library))
        yield
        if task is not None:
            task.cancel()

    app = FastAPI(
        title="StudioApps Pages API",
        version=__version__,
        summary="Simple, elegant websites from templates and sections.",
        lifespan=lifespan,
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/docs",
        redoc_url=None,
    )
    app.state.settings = settings
    app.state.library = core_library(settings.components_dir, settings.libraries_dir)
    app.state.library.packs = load_packs(settings, app.state.library)
    own_sections.reload(settings, app.state.library)
    app.state.login_throttle = LoginThrottle()
    app.state.login_key = secrets.token_bytes(32)  # signs the sign-in page's first step
    errors.install(app)

    v1 = APIRouter(prefix="/api/v1")
    for module in (
        system,
        auth_api,
        signin,
        looks,
        owner,
        sites,
        settings_api,
        media,
        templates,
        collections,
        components,
        integrations,
        domains,
        visual,
        packs,
        connections,
        builder,
        history,
        redirects,
        messages,
        visits,
        people,
        hooks,
        tools,
    ):
        v1.include_router(module.router)
    app.include_router(v1)
    app.include_router(devsite.public_router)
    app.include_router(devsite.router)
    app.include_router(publishing.router)
    app.include_router(owner.logos)
    if not settings.hub:

        @app.get("/_studio/health", include_in_schema=False)
        def studio_health() -> dict[str, str]:
            """For Docker's health check (behind StudioHub, hub.py answers this)."""
            return {"status": "ok", "version": __version__}

    app.include_router(web.router)  # last: it answers every other GET with the web app
    # Outermost: a request for a site's own domain is answered from its published files.
    app.add_middleware(PublishedSites, settings=settings, library=app.state.library)
    if settings.hub:
        return _behind_hub(settings, app)
    return app


def _behind_hub(settings: Settings, inner: FastAPI) -> FastAPI:
    """Behind StudioHub: the hub's calls at /_studio/, everything else at the base path, each
    request for the account the gateway names (see hub.py)."""
    import threading

    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    from .hub import GatewayOnly, HubKeys, install_scope, report_started, studio_router

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        threading.Thread(target=report_started, args=(settings,), daemon=True).start()
        threading.Thread(target=shop.keep_fresh, args=(settings, outer.state.library), daemon=True).start()
        yield

    outer = FastAPI(title="StudioApps Pages", version=__version__, lifespan=lifespan, openapi_url=None, docs_url=None)
    outer.state.settings = settings
    outer.state.library = inner.state.library
    errors.install(outer)
    outer.include_router(studio_router(settings, HubKeys(settings.hub_url), inner.state.library))
    install_scope(inner, settings)
    outer.mount(settings.base_path or "/", inner)
    # Added last, run first: only the gateway gets past, and only its X-Forwarded-For counts.
    outer.add_middleware(ProxyHeadersMiddleware, trusted_hosts=list(settings.gateway_ips))
    outer.add_middleware(GatewayOnly, gateway_ips=settings.gateway_ips)
    return outer
