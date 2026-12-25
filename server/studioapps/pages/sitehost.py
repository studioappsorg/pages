"""Serving published sites on their own domains.

The shared Caddy passes each site's domain to this app (see domains.py). A request whose Host
is a site's domain gets that site's published files, exactly as `publish` wrote them; every
other request goes on to the app. Only three things are dynamic:

- `/dl/<item>/`: counts the download, then sends the visitor to the file;
- `/_ps/health`: for uptime checks;
- `/_ps/hit`, `/_ps/leave`, `/_ps/forget`: detailed visits, for people who accepted the site's
  cookie question (tracking.py);
- a missing page: the site's 404.html, with status 404.

Nothing else of the app is reachable at a site's domain: not the editor, not the API.
"""

from __future__ import annotations

import json
import posixpath
import re
import sqlite3
from dataclasses import replace
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import anyio
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response

from . import __version__, geo, tracking, visits
from .config import Settings
from .db import connect, transaction
from .domains import Lookup

_DL = re.compile(r"^/dl/([A-Za-z0-9_-]{1,64})/?$")
_REFRESH = re.compile(r'url=([^"]+)"')
_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Frame-Options": "SAMEORIGIN",
}


def _host(scope: dict[str, Any]) -> str:
    for key, value in scope.get("headers") or []:
        if key == b"host":
            host: str = value.decode("latin-1").strip().lower()
            if host.startswith("["):
                return ""
            return host.rsplit(":", 1)[0] if ":" in host else host
    return ""


def _cache(path: Path) -> str:
    if path.suffix in (".html", ".xml", ".txt"):
        return "no-cache"
    return "public, max-age=86400"


def _file(path: Path, status: int = 200) -> Response:
    headers = {**_HEADERS, "Cache-Control": _cache(path)}
    if "/media/files/" in path.as_posix():
        headers["Content-Security-Policy"] = "sandbox"
    return FileResponse(path, status_code=status, headers=headers)


def _not_found(root: Path) -> Response:
    page = root / "404.html"
    if page.is_file():
        return _file(page, 404)
    return PlainTextResponse("Not found. This site hasn't been published yet.", status_code=404, headers=_HEADERS)


def _download(root: Path, folder: str, site_id: str, item_id: str) -> Response:
    stub = root / "dl" / item_id / "index.html"
    if not stub.is_file():
        return _not_found(root)
    found = _REFRESH.search(stub.read_text(encoding="utf-8"))
    target = posixpath.normpath(posixpath.join(f"/dl/{item_id}/", found.group(1))) if found else ""
    if not target.startswith("/media/files/"):
        return _not_found(root)
    try:
        conn = connect(Path(folder) / "sites" / site_id / "site.db")
        try:
            with transaction(conn):
                conn.execute("UPDATE items SET downloads = downloads + 1 WHERE id = ?", (item_id,))
        finally:
            conn.close()
    except sqlite3.Error:
        pass  # the visitor still gets their file
    return RedirectResponse(target, status_code=302, headers=_HEADERS)


_moved: dict[Path, tuple[float, dict[str, str]]] = {}


def _redirects(root: Path) -> dict[str, str]:
    """The published site's redirects (old address → new), read again when they're republished."""
    file = root / "_ps" / "redirects.json"
    try:
        stamp = file.stat().st_mtime
    except OSError:
        return {}
    cached = _moved.get(root)
    if cached is None or cached[0] != stamp:
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        _moved[root] = (stamp, {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {})
    return _moved[root][1]


def serve(folder: str, site_id: str, method: str, path: str) -> Response:
    if not _ID.match(site_id):
        return PlainTextResponse("Not found.", status_code=404)
    root = (Path(folder) / "sites" / site_id / "public").resolve()
    if path == "/_ps/health":
        return JSONResponse({"status": "ok", "version": __version__})
    if method not in ("GET", "HEAD"):
        return PlainTextResponse("Only reading is allowed here.", status_code=405, headers={"Allow": "GET, HEAD"})
    match = _DL.match(path)
    if match:
        return _download(root, folder, site_id, match.group(1))
    clean = posixpath.normpath("/" + path.lstrip("/"))
    if "\x00" in clean or any(part.startswith(".") for part in clean.split("/") if part):
        return _not_found(root)
    moved = _redirects(root).get(clean.rstrip("/") or "/")
    if moved is not None:
        return RedirectResponse(
            moved if moved.startswith("http") else moved.rstrip("/") + "/", status_code=301, headers=_HEADERS
        )
    target = (root / clean.lstrip("/")).resolve()
    if not target.is_relative_to(root):
        return _not_found(root)
    if target.is_dir():
        if not path.endswith("/"):
            return RedirectResponse(path + "/", status_code=301, headers=_HEADERS)
        target = target / "index.html"
    if target.is_file():
        return _file(target)
    return _not_found(root)


async def api_call(folder: str, site_id: str, scope: Any, receive: Any, private_ok: bool) -> Response:
    """`/_ps/api/<connection>/<path>`: a section calling one of the site's connections (see
    connections.py). The only part of a published site that isn't a file."""
    from .connections import CallError, call

    request = Request(scope, receive)
    _, _, rest = (scope.get("path") or "").partition("/_ps/api/")
    name, _, path = rest.partition("/")
    if request.method not in ("GET", "POST") or not _ID.match(site_id):
        return PlainTextResponse("Not found.", status_code=404)
    body = await request.body() if request.method == "POST" else None
    client = request.client.host if request.client else ""
    database = Path(folder) / "sites" / site_id / "site.db"

    def run() -> tuple[int, bytes, str]:
        conn = connect(database)
        try:
            return call(conn, Path(folder), site_id, name, "/" + path, request.url.query, request.method, body,
                        client, private_ok=private_ok)  # fmt: skip
        finally:
            conn.close()

    headers = {**_HEADERS, "Cache-Control": "no-store"}
    try:
        status, data, ctype = await anyio.to_thread.run_sync(run)
    except CallError as exc:
        return JSONResponse({"error": exc.message}, status_code=exc.status, headers=headers)
    except sqlite3.Error:
        return PlainTextResponse("Not found.", status_code=404)
    return Response(data, status_code=status, media_type=ctype, headers=headers)


async def form_post(folder: str, site_id: str, scope: Any, receive: Any, settings: Settings) -> Response:
    """`/_ps/form`: a message from a Contact form section (see forms.py). The visitor is sent back to
    the page, at the section's thanks."""
    from .forms import handle

    request = Request(scope, receive)
    if request.method != "POST" or not _ID.match(site_id):
        return PlainTextResponse("Not found.", status_code=404)
    raw = await request.form()
    form = {k: v for k, v in raw.items() if isinstance(v, str)}
    client = request.client.host if request.client else ""
    database = Path(folder) / "sites" / site_id / "site.db"
    try:
        outcome = await anyio.to_thread.run_sync(
            lambda: handle(database, Path(folder), site_id, form, client, settings)
        )
    except sqlite3.Error:
        outcome = None
    if outcome is None:
        return PlainTextResponse("Not found.", status_code=404)
    page = outcome.page.rstrip("/") + "/"
    return RedirectResponse(f"{page}#{outcome.anchor}", status_code=303, headers=_HEADERS)


async def shop_post(folder: str, site_id: str, scope: Any, receive: Any, settings: Settings, library: Any) -> Response:
    """`/_ps/shop`: Shop says that a product changed (see shop.py)."""
    from .shop import heard

    request = Request(scope, receive)
    if request.method != "POST" or not _ID.match(site_id):
        return PlainTextResponse("Not found.", status_code=404)
    body = b""
    async for part in request.stream():
        body += part
        if len(body) > 100_000:
            return PlainTextResponse("Too long.", status_code=413)
    signature = request.headers.get("x-studio-signature", "")
    here = replace(settings, data_dir=Path(folder))
    status = await anyio.to_thread.run_sync(lambda: heard(here, site_id, library, body, signature))
    return PlainTextResponse("", status_code=status)


_VISITOR_PATHS = ("/_ps/hit", "/_ps/leave", "/_ps/forget")


def _detailed(database: Path) -> bool:
    conn = connect(database)
    try:
        row = conn.execute("SELECT settings FROM site").fetchone()
    finally:
        conn.close()
    raw = json.loads((row["settings"] if row else None) or "{}")
    return bool(((raw.get("publishing") or {}).get("visitors") or {}).get("detailed"))


def _cookie(response: Response, value: str | None, secure: bool) -> None:
    """The visitor's id cookie: HttpOnly, and Secure whenever the site is reached over https (it is
    behind the edge; plain http is only ever a local trial)."""
    if value is None:
        response.delete_cookie(tracking.VISITOR, path="/", secure=secure, httponly=True, samesite="lax")
    else:
        response.set_cookie(tracking.VISITOR, value, max_age=tracking.VISITOR_DAYS * 86400, path="/",
                            secure=secure, httponly=True, samesite="lax")  # fmt: skip


async def visitor_post(folder: str, site_id: str, scope: Any, receive: Any, settings: Settings) -> Response:
    """`/_ps/hit` (a page opened), `/_ps/leave` (how long it was in view) and `/_ps/forget` (they
    declined after accepting). Nothing is kept without the visitor's yes (tracking.py)."""
    request = Request(scope, receive)
    headers = {**_HEADERS, "Cache-Control": "no-store"}
    nothing = Response(status_code=204, headers=headers)
    if request.method != "POST" or not _ID.match(site_id):
        return PlainTextResponse("Not found.", status_code=404)
    host = _host(scope)
    origin = request.headers.get("origin")
    if origin and origin != "null" and (urlsplit(origin).hostname or "").lower() != host:
        return PlainTextResponse("Not from this site.", status_code=403, headers=headers)
    raw = await request.body()
    try:
        body = json.loads(raw[:4096] or b"{}") if len(raw) <= 4096 else {}
    except ValueError:
        body = {}
    if not isinstance(body, dict):
        body = {}
    database = Path(folder) / "sites" / site_id / "site.db"
    visitor = request.cookies.get(tracking.VISITOR, "")
    path = (scope.get("path") or "").rstrip("/")
    secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "").lower() == "https"

    if path == "/_ps/forget":
        if visitor:
            await anyio.to_thread.run_sync(lambda: _with(database, lambda c: tracking.forget(c, visitor)))
        _cookie(nothing, None, secure)
        return nothing

    allowed = request.cookies.get(tracking.CONSENT) == "yes" and request.headers.get("sec-gpc") != "1"
    if not allowed:
        if visitor:
            _cookie(nothing, None, secure)
        return nothing

    if path == "/_ps/leave":
        try:
            view, seconds = int(body.get("view") or 0), float(body.get("seconds") or 0)
        except (TypeError, ValueError):
            return nothing
        if visitor:
            await anyio.to_thread.run_sync(lambda: _with(database, lambda c: tracking.leave(c, visitor, view, seconds)))
        return nothing

    address = request.client.host if request.client else ""
    agent = request.headers.get("user-agent", "")
    folder_geo = settings.geo_folder

    def record(conn: sqlite3.Connection) -> tuple[str, int] | None:
        if not _detailed(database):
            return None
        geo.keep_fresh(folder_geo, settings.geo_download)
        return tracking.hit(
            conn, visitor, path=str(body.get("path") or "/")[:300], title=str(body.get("title") or ""),
            referrer=str(body.get("referrer") or "")[:500], host=host, address=address, user_agent=agent,
            locate=lambda ip: geo.locate(folder_geo, ip),
        )  # fmt: skip

    try:
        done = await anyio.to_thread.run_sync(lambda: _with(database, record))
    except sqlite3.Error:
        return nothing
    if done is None:
        return nothing
    response = JSONResponse({"view": done[1]}, headers=headers)
    _cookie(response, done[0], secure)
    return response


def _with(database: Path, fn: Any) -> Any:
    if not database.is_file():
        return None
    conn = connect(database)
    try:
        return fn(conn)
    finally:
        conn.close()


class PublishedSites:
    """ASGI layer: requests for a site's domain are answered from its published files."""

    def __init__(self, app: Any, settings: Settings, library: Any = None) -> None:
        self.app = app
        self.library = library
        self.lookup = Lookup(settings)
        self.private_ok = not settings.hub
        self.settings = settings

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] == "http":
            found = self.lookup(_host(scope))
            if found is not None and (scope.get("path") or "").rstrip("/") == "/_ps/form":
                response = await form_post(found[0], found[1], scope, receive, self.settings)
                await response(scope, receive, send)
                return
            if found is not None and (scope.get("path") or "").rstrip("/") in _VISITOR_PATHS:
                response = await visitor_post(found[0], found[1], scope, receive, self.settings)
                await response(scope, receive, send)
                return
            if found is not None and (scope.get("path") or "").rstrip("/") == "/_ps/shop":
                response = await shop_post(found[0], found[1], scope, receive, self.settings, self.library)
                await response(scope, receive, send)
                return
            if found is not None and (scope.get("path") or "").startswith("/_ps/api/"):
                response = await api_call(found[0], found[1], scope, receive, self.private_ok)
                await response(scope, receive, send)
                return
            if found is not None:
                path = scope.get("path") or "/"
                response = serve(found[0], found[1], scope["method"], path)
                if (
                    scope["method"] == "GET"
                    and response.status_code == 200
                    and isinstance(response, FileResponse)
                    and str(response.path).endswith(".html")
                    and "/dl/" not in path
                ):
                    agent = next((v.decode("latin-1") for k, v in scope.get("headers") or [] if k == b"user-agent"), "")
                    client = scope.get("client") or ("", 0)
                    visits.later(Path(found[0]) / "sites" / found[1] / "site.db", path, str(client[0]), agent)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
