"""Other Studio apps a site can use: Forms for forms, Campaign for signup forms and Shop for products.

Each is connected per site with the app's address and an API key made in that app (read access
is enough). The key stays on the server: it's never sent back to the browser, never exported with
a template, and never written into published pages. Published pages only carry public addresses:

- Forms: the hosted form, `<address>/f/<slug>?embed=1`, shown in a frame that grows to fit.
- Campaign: the list's public signup address, `<address>/a/<account>/f/<list>`, which takes an
  ordinary form post, so the signup form is plain HTML drawn in the site's own theme.
- Shop: its products, kept with the site, and the address of its cart and checkout (shop.py).

Everything here asks the other app with the key; nothing on the published site does.
"""

from __future__ import annotations

import json
import re
import sqlite3
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit

from . import __version__
from .db import now, transaction
from .editing import Conflict

APPS = {"forms": "Forms", "campaign": "Campaign", "shop": "Shop"}
_ADDRESS = re.compile(r"^https?://[A-Za-z0-9.-]+(?::\d{1,5})?(?:/[A-Za-z0-9._~-]+)*$")
_LOCAL = {"localhost", "127.0.0.1", "::1"}
REF = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
"""What a form's slug, a list's id and a Campaign account id look like (they go into addresses)."""


class AppError(Exception):
    """The other app couldn't be reached or didn't answer as expected (shown to the owner)."""

    def __init__(self, message: str, status: int = 502) -> None:
        super().__init__(message)
        self.message, self.status = message, status


# --------------------------------------------------------------------------- talking to the apps

Fetch = Callable[[str, str], tuple[int, Any]]
"""(url, api key) → (status, parsed JSON or None). Swapped out in tests."""


def _fetch(url: str, key: str) -> tuple[int, Any]:
    request = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {key}",
            "Accept": "application/json",
            "User-Agent": f"Pages/{__version__}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as reply:
            body = reply.read(2_000_000)
            status = reply.status
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise AppError(f"Couldn't reach it: {reason}") from None
    try:
        return status, json.loads(body)
    except ValueError:
        return status, None


fetch: Fetch = _fetch


def _get(link: dict[str, Any], label: str, path: str) -> Any:
    status, body = fetch(link["url"] + path, link.get("key", ""))
    if status == 401 or status == 403:
        raise AppError(f"{label} didn't accept the API key.", 409)
    if status != 200 or body is None:
        raise AppError(f"{label} answered {status}. Is the address right?")
    return body


# --------------------------------------------------------------------------- settings


def normalise_address(value: Any) -> str:
    url = str(value or "").strip().rstrip("/")
    if not url:
        return ""
    if not _ADDRESS.match(url):
        raise Conflict("The address looks like https://forms.example.com (a folder after it is fine).")
    parts = urlsplit(url)
    if parts.scheme == "http" and (parts.hostname or "") not in _LOCAL:
        raise Conflict("Use an https:// address, so the API key travels safely.")
    return url


def _all(conn: sqlite3.Connection) -> tuple[dict[str, Any], dict[str, Any]]:
    raw = json.loads(conn.execute("SELECT settings FROM site").fetchone()["settings"] or "{}")
    apps = raw.get("integrations")
    return raw, apps if isinstance(apps, dict) else {}


def _entry(apps: Any, app: str) -> dict[str, Any]:
    found = apps.get(app) if isinstance(apps, dict) else None
    return dict(found) if isinstance(found, dict) else {}


def link(conn: sqlite3.Connection, app: str) -> dict[str, Any]:
    """The stored connection, key included: for this module only."""
    if app not in APPS:
        raise Conflict("Unknown app.")
    return _entry(_all(conn)[1], app)


def public_view(conn: sqlite3.Connection) -> dict[str, Any]:
    """The connections as the settings screen sees them: no keys."""
    apps = _all(conn)[1]
    out = {}
    for app, label in APPS.items():
        found = _entry(apps, app)
        out[app] = {
            "name": label,
            "url": found.get("url", ""),
            "hasKey": bool(found.get("key")),
            "connected": bool(found.get("url") and found.get("key")),
            "check": found.get("check"),
        }
    return out


def save(conn: sqlite3.Connection, app: str, url: Any, key: Any) -> dict[str, Any]:
    """Set an app's address and key. A key of None keeps the saved one; an empty address
    disconnects the app (its sections stop showing on the site until it's connected again)."""
    if app not in APPS:
        raise Conflict("Unknown app.")
    address = normalise_address(url)
    with transaction(conn):
        raw, apps = _all(conn)
        current = _entry(apps, app)
        if not address:
            apps.pop(app, None)
        else:
            new_key = current.get("key", "") if key is None else str(key).strip()
            if len(new_key) > 500 or any(ord(c) < 33 for c in new_key):
                raise Conflict("That API key doesn't look right.")
            same = address == current.get("url") and new_key == current.get("key")
            apps[app] = {"url": address, "key": new_key, "account": current.get("account", "") if same else ""}
            if same and current.get("check"):
                apps[app]["check"] = current["check"]
        raw["integrations"] = apps
        conn.execute("UPDATE site SET settings = ?, updated_at = ?", (json.dumps(raw), now()))
    view: dict[str, Any] = public_view(conn)[app]
    return view


def check(conn: sqlite3.Connection, app: str) -> dict[str, Any]:
    """Ask the app who the key belongs to (`GET /api/v1/me`), and remember the answer."""
    found = link(conn, app)
    label = APPS[app]
    if not found.get("url") or not found.get("key"):
        raise Conflict(f"Add {label}'s address and an API key first.")
    account = ""
    try:
        me = _get(found, label, "/api/v1/me")
        name = str(me.get("name") or "API key") if isinstance(me, dict) else "API key"
        account = str(me.get("account_id") or "") if isinstance(me, dict) else ""
        if account and not REF.match(account):
            account = ""
        result = {"ok": True, "message": f"Connected to {label} as “{name}”."}
    except AppError as exc:
        result = {"ok": False, "message": exc.message}
    result["checkedAt"] = now()
    with transaction(conn):
        raw, apps = _all(conn)
        if isinstance(apps.get(app), dict):
            apps[app]["check"] = result
            apps[app]["account"] = account
            raw["integrations"] = apps
            conn.execute("UPDATE site SET settings = ?", (json.dumps(raw),))
    view: dict[str, Any] = public_view(conn)[app]
    return view


def _rows(body: Any) -> list[Any]:
    rows = body.get("data") if isinstance(body, dict) else body
    return rows if isinstance(rows, list) else []


def forms(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Forms' published forms that are taking answers."""
    found = link(conn, "forms")
    if not found.get("url"):
        raise AppError("Forms isn't connected. Connect it in Settings → Studio Apps.", 409)
    out = []
    for row in _rows(_get(found, "Forms", "/api/v1/forms?status=open&limit=100")):
        if not isinstance(row, dict) or not REF.match(str(row.get("slug") or "")):
            continue
        if row.get("status") not in (None, "open", "published"):
            continue
        title = str(row.get("title") or row.get("name") or row["slug"])[:200]
        out.append({"id": str(row.get("id") or "")[:80], "slug": row["slug"], "title": title})
    return out


def lists(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Campaign's lists, and whether each one's signup form is switched on."""
    found = link(conn, "campaign")
    if not found.get("url"):
        raise AppError("Campaign isn't connected. Connect it in Settings → Studio Apps.", 409)
    out = []
    for row in _rows(_get(found, "Campaign", "/api/v1/lists?limit=200")):
        if not isinstance(row, dict) or not REF.match(str(row.get("id") or "")):
            continue
        signup = _entry(row, "signup")
        out.append({
            "id": row["id"],
            "name": str(row.get("name") or row["id"])[:200],
            "doubleOptIn": bool(row.get("double_opt_in")),
            "signupOpen": bool(signup.get("enabled")),
        })  # fmt: skip
    return out


# --------------------------------------------------------------------------- for rendering


def render_links(settings_json: dict[str, Any]) -> dict[str, dict[str, str]]:
    """Public addresses only (no keys), for pages: {"forms": {"url": …}, "campaign": {…}}."""
    apps = settings_json.get("integrations")
    out: dict[str, dict[str, str]] = {}
    for app in APPS:
        found = _entry(apps, app)
        if found.get("url") and found.get("key"):
            out[app] = {"url": str(found["url"]), "account": str(found.get("account") or "")}
    return out


def frame_origins(apps: dict[str, dict[str, str]]) -> list[str]:
    """Origins that a page may show in a frame (the editor's preview allows only these)."""
    origins = []
    for app in ("forms",):
        if app in apps:
            parts = urlsplit(apps[app]["url"])
            origins.append(f"{parts.scheme}://{parts.netloc}")
    return origins
