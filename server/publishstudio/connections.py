"""Connections: APIs a site's sections may call (Settings → Connections).

A connection is a name (`ephemeris`), a base address, how its key is sent (a header, a bearer token or a
query value) and what may be called: allowed paths (`/positions`, `/chart/*`) and methods. Sections
reach it through the site's own address, `/_ps/api/<name>/<path>`; this module checks the call, adds
the key and returns the answer. So:

- **The key never reaches the browser** or the published files. It's stored encrypted (Fernet, with a key
  file kept in the data folder, `secret.key`) and decrypted only to make a call.
- **It isn't an open relay:** only the listed paths and methods, under the base address; no redirects
  are followed; answers must be JSON or text, at most 2 MB.
- **Answers are cached** (per connection, `cache_seconds`) and **visitors are rate-limited**
  (`per_minute` calls per address per minute).
- **Addresses are checked:** never link-local or cloud metadata addresses; with StudioHub (other people's
  sites on the same server) never private or loopback ones either.

The same calls fill sections at publish (the *From an API* section), with the same checks.
"""

from __future__ import annotations

import ipaddress
import json
import re
import socket
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from . import __version__
from .db import now, transaction
from .editing import Conflict

NAME = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
AUTH = ("none", "header", "bearer", "query")
METHODS = ("GET", "POST")
_PATTERN = re.compile(r"^/[A-Za-z0-9._~*-]*(?:/[A-Za-z0-9._~*-]*){0,15}$")
_HEADER = re.compile(r"^[A-Za-z][A-Za-z0-9-]{0,60}$")
_QUERY_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_.-]{0,60}$")
MAX_ANSWER = 2_000_000
MAX_BODY = 64_000


class CallError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status, self.message = status, message


@dataclass(frozen=True, slots=True)
class Connection:
    name: str
    base_url: str
    auth: str
    auth_name: str
    has_key: bool
    paths: tuple[str, ...]
    methods: tuple[str, ...]
    cache_seconds: int
    per_minute: int

    def summary(self) -> dict[str, Any]:
        return {
            "name": self.name, "baseUrl": self.base_url, "auth": self.auth, "authName": self.auth_name,
            "hasKey": self.has_key, "paths": list(self.paths), "methods": list(self.methods),
            "cacheSeconds": self.cache_seconds, "perMinute": self.per_minute,
        }  # fmt: skip


# --------------------------------------------------------------------------- keys at rest


def _fernet(data_root: Path) -> Fernet:
    path = data_root / "secret.key"
    if not path.is_file():
        data_root.mkdir(parents=True, exist_ok=True)
        path.write_bytes(Fernet.generate_key())
        path.chmod(0o600)
    return Fernet(path.read_bytes().strip())


def _encrypt(data_root: Path, secret: str) -> str:
    return _fernet(data_root).encrypt(secret.encode()).decode() if secret else ""


def _decrypt(data_root: Path, token: str) -> str:
    if not token:
        return ""
    try:
        return _fernet(data_root).decrypt(token.encode()).decode()
    except InvalidToken:
        raise CallError(502, "The connection's key can't be read; enter it again in Settings.") from None


# --------------------------------------------------------------------------- storing


def _row(r: sqlite3.Row) -> Connection:
    return Connection(
        name=r["name"], base_url=r["base_url"], auth=r["auth"], auth_name=r["auth_name"], has_key=bool(r["secret"]),
        paths=tuple(json.loads(r["paths"] or "[]")), methods=tuple(json.loads(r["methods"] or '["GET"]')),
        cache_seconds=int(r["cache_seconds"]), per_minute=int(r["per_minute"]),
    )  # fmt: skip


def list_connections(conn: sqlite3.Connection) -> list[Connection]:
    return [_row(r) for r in conn.execute("SELECT * FROM connections ORDER BY name")]


def get_connection(conn: sqlite3.Connection, name: str) -> tuple[Connection, str] | None:
    """A connection and its encrypted key."""
    r = conn.execute("SELECT * FROM connections WHERE name = ?", (name,)).fetchone()
    return (_row(r), r["secret"]) if r else None


def _base_url(value: Any) -> str:
    url = str(value or "").strip().rstrip("/")
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("https", "http") or not parts.hostname or parts.username or parts.password:
        raise Conflict("Give the API's address, starting https:// (or http:// for one on this computer).")
    if parts.query or parts.fragment:
        raise Conflict("The address can't have ? or # in it; add those in the section.")
    return url


def save_connection(conn: sqlite3.Connection, data_root: Path, value: Any, *, name: str | None = None) -> Connection:
    """Create (name None) or update a connection. An empty key keeps the stored one; `clearKey`
    removes it."""
    if not isinstance(value, dict):
        raise Conflict("A connection must be an object.")
    new_name = str(value.get("name", name or "")).strip().lower()
    if not NAME.match(new_name):
        raise Conflict("A connection's name is a short lowercase word, like ephemeris.")
    auth = str(value.get("auth", "none"))
    if auth not in AUTH:
        raise Conflict(f"How the key is sent must be one of: {', '.join(AUTH)}.")
    auth_name = str(value.get("authName", "")).strip()
    if auth == "header" and not _HEADER.match(auth_name):
        raise Conflict("Name the header the key goes in, like X-API-Key.")
    if auth == "query" and not _QUERY_NAME.match(auth_name):
        raise Conflict("Name the query value the key goes in, like key.")
    paths = [str(p).strip() for p in value.get("paths") or [] if str(p).strip()]
    if not paths or len(paths) > 30 or not all(_PATTERN.match(p) and ".." not in p for p in paths):
        raise Conflict("List the paths sections may call, like /positions or /chart/* (* stands for one part).")
    methods = [m for m in METHODS if m in (value.get("methods") or ["GET"])] or ["GET"]
    cache = max(0, min(86_400, int(value.get("cacheSeconds", 300) or 0)))
    per_minute = max(1, min(600, int(value.get("perMinute", 30) or 30)))
    base = _base_url(value.get("baseUrl"))
    secret = str(value.get("key", "") or "")
    stamp = now()
    existing = get_connection(conn, name) if name else None
    if name and existing is None:
        raise Conflict(f"There's no connection called {name}.")
    if (name is None or new_name != name) and get_connection(conn, new_name):
        raise Conflict(f"There's already a connection called {new_name}.")
    stored = _encrypt(data_root, secret) if secret else ("" if value.get("clearKey") or not existing else existing[1])
    if auth == "none":
        stored = ""
    with transaction(conn):
        if name:
            conn.execute(
                "UPDATE connections SET name = ?, base_url = ?, auth = ?, auth_name = ?, secret = ?, paths = ?, methods = ?,"
                " cache_seconds = ?, per_minute = ?, updated_at = ? WHERE name = ?",
                (
                    new_name,
                    base,
                    auth,
                    auth_name,
                    stored,
                    json.dumps(paths),
                    json.dumps(methods),
                    cache,
                    per_minute,
                    stamp,
                    name,
                ),
            )
        else:
            conn.execute(
                "INSERT INTO connections (name, base_url, auth, auth_name, secret, paths, methods, cache_seconds,"
                " per_minute, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    new_name,
                    base,
                    auth,
                    auth_name,
                    stored,
                    json.dumps(paths),
                    json.dumps(methods),
                    cache,
                    per_minute,
                    stamp,
                    stamp,
                ),
            )
    found = get_connection(conn, new_name)
    assert found is not None
    _forget(new_name)
    return found[0]


def delete_connection(conn: sqlite3.Connection, name: str) -> None:
    with transaction(conn):
        conn.execute("DELETE FROM connections WHERE name = ?", (name,))
    _forget(name)


# --------------------------------------------------------------------------- calling

_lock = threading.Lock()
_cache: dict[tuple[str, ...], tuple[float, int, bytes, str]] = {}
_calls: dict[tuple[str, str, str], list[float]] = {}


def _forget(name: str) -> None:
    with _lock:
        for key in [k for k in _cache if k[1] == name]:
            _cache.pop(key, None)


def path_allowed(path: str, patterns: tuple[str, ...]) -> bool:
    """`*` stands for one part of the path; a pattern ending `/**` allows anything below it."""
    parts = path.strip("/").split("/") if path.strip("/") else []
    for pattern in patterns:
        want = pattern.strip("/").split("/") if pattern.strip("/") else []
        if want and want[-1] == "**":
            if len(parts) >= len(want) - 1 and all(w in ("*", p) for w, p in zip(want[:-1], parts, strict=False)):
                return True
            continue
        if len(want) == len(parts) and all(w == "*" or w == p for w, p in zip(want, parts, strict=True)):
            return True
    return False


def _check_host(url: str, private_ok: bool) -> None:
    host = urllib.parse.urlsplit(url).hostname or ""
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        raise CallError(502, f"Couldn't find {host}.") from None
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved:
            raise CallError(403, "That address isn't allowed.")
        if not private_ok and (ip.is_private or ip.is_loopback):
            raise CallError(403, "Connections can't reach private addresses on this server.")


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None  # a redirect comes back as the answer (3xx), never followed


_opener = urllib.request.build_opener(_NoRedirects)


def call(
    conn: sqlite3.Connection, data_root: Path, site_key: str, name: str, path: str, query: str = "",
    method: str = "GET", body: bytes | None = None, client: str = "", *, private_ok: bool = True,
) -> tuple[int, bytes, str]:  # fmt: skip
    """Call a connection for a section: `(status, body, content type)`. CallError when it isn't allowed."""
    found = get_connection(conn, name)
    if found is None:
        raise CallError(404, f"There's no connection called {name}.")
    connection, secret = found
    if method not in connection.methods:
        raise CallError(405, f"{name} doesn't allow {method}.")
    if not path.startswith("/") or ".." in path or "//" in path or "\\" in path or "\x00" in path:
        raise CallError(400, "That path isn't allowed.")
    if not path_allowed(path, connection.paths):
        raise CallError(403, f"{name} doesn't allow {path}.")
    if body is not None and len(body) > MAX_BODY:
        raise CallError(413, "That's too much to send.")
    query = query[:2000]

    stamp = time.monotonic()
    key = (site_key, name, method, path, query)
    with _lock:
        if client:
            recent = [t for t in _calls.get((site_key, name, client), []) if stamp - t < 60]
            if len(recent) >= connection.per_minute:
                raise CallError(429, "Too many requests; try again in a minute.")
            _calls[(site_key, name, client)] = [*recent, stamp]
            if len(_calls) > 20_000:
                _calls.clear()
        hit = _cache.get(key) if method == "GET" else None
        if hit and hit[0] > stamp:
            return hit[1], hit[2], hit[3]

    params = urllib.parse.parse_qsl(query, keep_blank_values=True)
    headers = {"Accept": "application/json, text/plain;q=0.8", "User-Agent": f"PublishStudio/{__version__}"}
    key_value = _decrypt(data_root, secret) if connection.auth != "none" else ""
    if connection.auth == "header" and key_value:
        headers[connection.auth_name] = key_value
    elif connection.auth == "bearer" and key_value:
        headers["Authorization"] = f"Bearer {key_value}"
    elif connection.auth == "query" and key_value:
        params = [(k, v) for k, v in params if k != connection.auth_name] + [(connection.auth_name, key_value)]
    url = (
        connection.base_url
        + urllib.parse.quote(path, safe="/-._~*")
        + (f"?{urllib.parse.urlencode(params)}" if params else "")
    )
    _check_host(url, private_ok)
    if body is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with _opener.open(request, timeout=10) as reply:
            status, ctype, data = reply.status, reply.headers.get("Content-Type", ""), reply.read(MAX_ANSWER + 1)
    except urllib.error.HTTPError as exc:
        status, ctype, data = (
            exc.code,
            exc.headers.get("Content-Type", "") if exc.headers else "",
            exc.read(MAX_ANSWER + 1),
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise CallError(502, f"Couldn't reach {name}: {getattr(exc, 'reason', exc)}") from None
    if len(data) > MAX_ANSWER:
        raise CallError(502, f"{name}'s answer is too big.")
    mime = ctype.split(";")[0].strip().lower()
    if mime not in ("application/json", "text/plain") and not mime.endswith("+json"):
        raise CallError(502, f"{name} didn't answer with JSON or text.")
    if 300 <= status < 400 or status >= 500:
        raise CallError(502, f"{name} answered {status}.")
    if key_value and key_value.encode() in data:
        data = data.replace(key_value.encode(), b"[key]")  # an API that echoes the key back never shows it
    result = (status, data, "application/json" if mime.endswith("json") else "text/plain; charset=utf-8")
    if method == "GET" and status == 200 and connection.cache_seconds:
        with _lock:
            _cache[key] = (stamp + connection.cache_seconds, *result)
            if len(_cache) > 5_000:
                _cache.clear()
    return result


def fetch_json(conn: sqlite3.Connection, data_root: Path, site_key: str, name: str, path: str, query: str = "",
               *, private_ok: bool = True) -> Any:  # fmt: skip
    """A GET for filling a section at publish: the parsed JSON (CallError if it fails)."""
    status, data, ctype = call(conn, data_root, site_key, name, path, query, private_ok=private_ok)
    if status >= 400:
        raise CallError(502, f"{name} answered {status}.")
    if not ctype.startswith("application/json"):
        raise CallError(502, f"{name} didn't answer with JSON.")
    try:
        return json.loads(data)
    except ValueError:
        raise CallError(502, f"{name}'s answer isn't valid JSON.") from None
