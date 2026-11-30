"""Application factory."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from . import __version__, devsite, errors, web
from .api import auth as auth_api
from .api import collections, components, integrations, media, publishing, sites, system, templates
from .api import settings as settings_api
from .auth import LoginThrottle
from .config import Settings
from .db import migrate
from .render.components import load_core
from .sites import seed_sample
from .templates import register_starters

log = logging.getLogger("publishstudio")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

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
        yield

    app = FastAPI(
        title="PublishStudio API",
        version=__version__,
        summary="Simple, elegant websites from templates and sections.",
        lifespan=lifespan,
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/docs",
        redoc_url=None,
    )
    app.state.settings = settings
    app.state.library = load_core(settings.components_dir)
    app.state.login_throttle = LoginThrottle()
    errors.install(app)

    v1 = APIRouter(prefix="/api/v1")
    for module in (system, auth_api, sites, settings_api, media, templates, collections, components, integrations):
        v1.include_router(module.router)
    app.include_router(v1)
    app.include_router(devsite.router)
    app.include_router(publishing.router)
    app.include_router(web.router)  # last: it answers every other GET with the web app
    return app
