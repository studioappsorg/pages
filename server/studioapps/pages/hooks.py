"""Hooks (0.20): Pages tells other programs when something happens on a site.

A hook is an address that's sent a small JSON message (POST) when one of three things happens:

- `published`: the site was published. The message carries a link to a zip of the published files,
  good for an hour, so a script can copy the site somewhere else (another host, a CDN, a backup);
- `message`: a visitor sent a message with a Contact form section;
- `saved`: a page or post was changed (at most every ten minutes for each, like its history).

Each message is signed with the hook's secret: `X-Pages-Signature: sha256=<hex HMAC-SHA256 of the
body>`, so the receiver can tell it came from this site. Messages go out in the background, one try
each with a ten-second limit; the last answer is shown in Settings → Hooks. Addresses are checked
as connections' are (never link-local or cloud metadata ones; behind StudioHub, never private).

Packs can offer hooks ready to fill in (pack.json `hooks`), such as "copy to my host".
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from . import __version__
from .connections import CallError, _check_host, _decrypt, _encrypt, _opener
from .db import connect, now, transaction
from .editing import Conflict
from .ids import new_id

log = logging.getLogger("pages")

EVENTS = ("published", "message", "saved")
MAX_HOOKS = 20

PRIVATE_OK = True
"""Whether hooks may reach this server's private addresses: yes on its own, no behind StudioHub
(other accounts' apps share the server). Set when the app starts."""

_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="hooks")

HUB: tuple[str, str, str] | None = None
"""Behind StudioHub: (its address, this install's credential, Pages' base path). Set at start."""


EVENT_TYPES = {"message": "message.received", "published": "site.published", "saved": "page.saved"}
"""Hooks' own event names, and the contract 2 type each is sent as."""


def event_body(
    conn: sqlite3.Connection, event_type: str, event_id: str, data: dict[str, Any], link: str = ""
) -> dict[str, Any]:
    """A contract 2 event (StudioHub design §4.3): the same body for the hub and for hooks. Behind
    the hub the account is the hub's folder the site lives in (<hub root>/<account>/pages/sites/
    <site>/); on its own there's no account."""
    database = Path(conn.execute("PRAGMA database_list").fetchone()["file"])
    site = conn.execute("SELECT name FROM site").fetchone()
    base_path = HUB[2] if HUB is not None else ""
    email = str(data.get("email") or "")
    return {
        "id": event_id,
        "type": event_type,
        "account": _data_root(conn).parent.name if HUB is not None else None,
        "occurred_at": now(),
        "actor": {"type": "visitor", "email": email, "name": str(data.get("name") or "")} if email else None,
        "data": {"site": {"id": database.parent.name, "name": site["name"] if site else ""}, **data},
        "link": f"{base_path}{link}" if link else None,
    }


def tell_hub(conn: sqlite3.Connection, event_type: str, event_id: str, data: dict[str, Any], link: str = "") -> bool:
    """A contract 2 event for StudioHub's activity feed and automations, in the background."""
    if HUB is None:
        return False
    hub_url, credential, _ = HUB
    body = json.dumps(event_body(conn, event_type, event_id, data, link), ensure_ascii=False).encode()

    def send() -> None:
        for attempt in range(3):
            request = urllib.request.Request(
                f"{hub_url}/_hub/api/apps/pages/events", data=body, method="POST",
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {credential}"},
            )  # fmt: skip
            try:
                with urllib.request.urlopen(request, timeout=10) as response:  # the hub's internal address
                    response.read()
                return
            except (OSError, ValueError) as exc:
                if attempt == 2:
                    log.info("Couldn't tell StudioHub about %s: %s", event_type, exc)
                time.sleep(2 * (attempt + 1))

    _pool.submit(send)
    return True


_archives: dict[str, tuple[Path, float]] = {}
"""Download tokens for published sites' zips: token → (the site's public folder, expiry)."""
ARCHIVE_SECONDS = 3600


def _address(value: Any) -> str:
    url = str(value or "").strip()
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("https", "http") or not parts.hostname or parts.username or parts.password:
        raise Conflict("Give the hook's address, starting https:// (or http:// for one on this computer).")
    if parts.scheme == "http" and parts.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise Conflict("A hook's address must start https://, so what's sent can't be read on the way.")
    return url


def _data_root(conn: sqlite3.Connection) -> Path:
    """The data folder a site database belongs to (<data>/sites/<site>/site.db), for the key file."""
    row = conn.execute("PRAGMA database_list").fetchone()
    return Path(row["file"]).parents[2]


def _public(row: sqlite3.Row, presets: dict[str, str] | None = None) -> dict[str, Any]:
    return {
        "id": row["id"], "name": row["name"], "event": row["event"], "url": row["url"],
        "active": bool(row["active"]), "hasSecret": bool(row["secret"]),
        "last": {"status": row["last_status"], "at": row["last_at"], "error": row["last_error"]}
        if row["last_at"] else None,
        "preset": row["preset"], "presetName": (presets or {}).get(row["preset"] or ""),
    }  # fmt: skip


def listing(conn: sqlite3.Connection, presets: dict[str, str] | None = None) -> list[dict[str, Any]]:
    return [_public(r, presets) for r in conn.execute("SELECT * FROM hooks ORDER BY rowid")]


def save(conn: sqlite3.Connection, data_root: Path, given: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Replace the site's hooks with `given`. A hook keeps its secret unless a new one is given;
    a new hook without one gets a random secret (shown once, in the answer)."""
    if len(given) > MAX_HOOKS:
        raise Conflict(f"A site can have up to {MAX_HOOKS} hooks.")
    old = {r["id"]: r for r in conn.execute("SELECT * FROM hooks")}
    shown: dict[str, str] = {}
    with transaction(conn):
        conn.execute("DELETE FROM hooks")
        for h in given:
            event = str(h.get("event") or "")
            if event not in EVENTS:
                raise Conflict(f"A hook's event is one of {', '.join(EVENTS)}.")
            url = _address(h.get("url"))
            name = str(h.get("name") or "").strip()[:80] or urllib.parse.urlsplit(url).hostname or "Hook"
            hid = str(h.get("id") or "")
            before = old.get(hid)
            if before is None:
                hid = new_id("hook", 10)
            secret = str(h.get("secret") or "")
            if secret:
                stored = _encrypt(data_root, secret[:200])
            elif before is not None and before["secret"]:
                stored = before["secret"]
            else:
                made = secrets.token_urlsafe(24)
                shown[hid] = made
                stored = _encrypt(data_root, made)
            keep = before if before is not None and before["url"] == url and before["event"] == event else None
            conn.execute(
                "INSERT INTO hooks (id, name, event, url, secret, active, preset, last_status, last_at, last_error,"
                " created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (hid, name, event, url, stored, 1 if h.get("active", True) else 0, str(h.get("preset") or "") or None,
                 keep["last_status"] if keep else None, keep["last_at"] if keep else None,
                 keep["last_error"] if keep else None,
                 before["created_at"] if before is not None else now()),
            )  # fmt: skip
    out = listing(conn)
    for h in out:
        if h["id"] in shown:
            h["secret"] = shown[h["id"]]
    return out


# --------------------------------------------------------------------------- sending


def sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def _send(url: str, secret: str, event: str, body: bytes, private_ok: bool) -> tuple[int, str]:
    """(status, error): one try. Never raises."""
    try:
        _check_host(url, private_ok)
        request = urllib.request.Request(
            url, data=body, method="POST",
            headers={"Content-Type": "application/json", "User-Agent": f"Pages/{__version__}",
                     "X-Pages-Event": event, "X-Pages-Delivery": new_id("dlv", 12),
                     "X-Pages-Signature": sign(secret, body)},
        )  # fmt: skip
        with _opener.open(request, timeout=10) as reply:
            reply.read(65536)
            return reply.status, ""
    except urllib.error.HTTPError as exc:
        return exc.code, f"answered {exc.code}"
    except CallError as exc:
        return 0, exc.message
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return 0, f"couldn't reach it: {getattr(exc, 'reason', exc)}"


def _record(database: Path, hook_id: str, status: int, error: str) -> None:
    conn = connect(database)
    try:
        conn.execute(
            "UPDATE hooks SET last_status = ?, last_at = ?, last_error = ? WHERE id = ?",
            (status, now(), error[:300] or None, hook_id),
        )
    finally:
        conn.close()


def _deliver(database: Path, hook_id: str, url: str, secret: str, event: str, body: bytes, private_ok: bool) -> None:
    status, error = _send(url, secret, event, body, private_ok)
    if error:
        log.warning("Hook %s (%s): %s", hook_id, event, error)
    try:
        _record(database, hook_id, status, error)
    except sqlite3.Error:
        log.exception("Couldn't note how hook %s went", hook_id)


def fire(
    conn: sqlite3.Connection,
    event: str,
    data: dict[str, Any],
    *,
    wait: bool = False,
    contract: tuple[str, dict[str, Any], str] | None = None,
) -> int:
    """Send `event` to the site's hooks for it, in the background. Returns how many were sent.

    The body is the contract 2 event (`id`, `type`, `account`, `occurred_at`, `actor`, `data`,
    `link`): `contract` is (its id, its data, its link), else `data` is used. The keys hooks had
    before 0.27 (`event`, `site`, `at` and `data`'s own) are kept alongside until 0.29."""
    try:
        rows = conn.execute("SELECT * FROM hooks WHERE event = ? AND active = 1", (event,)).fetchall()
    except sqlite3.OperationalError:  # a database from before hooks
        return 0
    if not rows:
        return 0
    site = conn.execute("SELECT name FROM site").fetchone()
    database = Path(conn.execute("PRAGMA database_list").fetchone()["file"])
    root = _data_root(conn)
    event_id, event_data, link = contract or (new_id("evt", 12), data, "")
    body = json.dumps(
        {**event_body(conn, EVENT_TYPES.get(event, event), event_id, event_data, link),
         "event": event, "site": {"id": database.parent.name, "name": site["name"] if site else ""}, "at": now(),
         **data},
        ensure_ascii=False,
    ).encode()  # fmt: skip
    futures = []
    for row in rows:
        try:
            secret = _decrypt(root, row["secret"])
        except CallError:
            _record(database, row["id"], 0, "its secret can't be read; enter it again")
            continue
        futures.append(_pool.submit(_deliver, database, row["id"], row["url"], secret, event, body, PRIVATE_OK))
    if wait:
        for f in futures:
            f.result()
    return len(futures)


def try_hook(conn: sqlite3.Connection, hook_id: str) -> dict[str, Any]:
    """Send a `ping` to one hook now and say how it went."""
    row = conn.execute("SELECT * FROM hooks WHERE id = ?", (hook_id,)).fetchone()
    if row is None:
        raise Conflict("Save the hook first.")
    database = Path(conn.execute("PRAGMA database_list").fetchone()["file"])
    site = conn.execute("SELECT name FROM site").fetchone()
    body = json.dumps({"event": "ping", "hook": row["event"], "site": {"id": database.parent.name,
                       "name": site["name"]}, "at": now()}).encode()  # fmt: skip
    try:
        secret = _decrypt(_data_root(conn), row["secret"])
    except CallError as exc:
        return {"ok": False, "status": 0, "message": exc.message}
    status, error = _send(row["url"], secret, "ping", body, PRIVATE_OK)
    _record(database, hook_id, status, error)
    ok = 200 <= status < 300
    return {"ok": ok, "status": status, "message": "It answered OK." if ok else f"It {error or 'failed'}."}


# --------------------------------------------------------------------------- the published files


def archive_link(public: Path) -> str:
    """A token for downloading the published site as a zip, good for an hour."""
    moment = time.monotonic()
    for token, (_, until) in list(_archives.items()):
        if until < moment:
            _archives.pop(token, None)
    token = secrets.token_urlsafe(32)
    _archives[token] = (public, moment + ARCHIVE_SECONDS)
    return token


def archive_folder(token: str) -> Path | None:
    found = _archives.get(token)
    if found is None or found[1] < time.monotonic():
        return None
    return found[0]
