"""Errors as problem JSON (RFC 9457), the same shape every Studio app answers with."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .editing import Conflict
from .sites import NotFound


def _problem(status: int, title: str, detail: str | None = None) -> JSONResponse:
    body: dict[str, object] = {"type": "about:blank", "title": title, "status": status}
    if detail:
        body["detail"] = detail
    return JSONResponse(body, status_code=status, media_type="application/problem+json")


def install(app: FastAPI) -> None:
    @app.exception_handler(NotFound)
    async def not_found(_: Request, exc: NotFound) -> JSONResponse:
        return _problem(404, "Not found", f"{exc.args[0]} doesn't exist" if exc.args else None)

    @app.exception_handler(Conflict)
    async def conflict(_: Request, exc: Conflict) -> JSONResponse:
        return _problem(409, "Can't do that", str(exc))

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) and exc.detail else None
        titles = {
            401: "Not signed in",
            403: "Not allowed",
            404: "Not found",
            409: "Can't do that",
            422: "Check what you entered",
            429: "Too many attempts",
        }
        return _problem(exc.status_code, titles.get(exc.status_code, "Error"), detail)
