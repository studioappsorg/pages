"""Running behind StudioHub (STUDIO_HUB=on). The same contract as Campaign's hub.py.

StudioHub signs people in, says which apps they may open and with what role, and sends every
request for Pages through its gateway (the server's shared Caddy) at STUDIO_BASE_PATH,
e.g. /pages. The gateway adds X-Studio-* headers saying which account and person a request is
for, and has already checked their session, their access and, for changes, their security token.

Each hub account gets a whole Pages data folder of its own, `<hub data>/<username>/pages/`
(its people, sites, templates and media), so an account can be backed up, moved or deleted by
copying one folder. Here Pages:

- believes the headers, and X-Forwarded-For, only from the gateway (STUDIO_GATEWAY_IPS);
- knows people by the hub's id, adding anyone it hasn't met yet as they arrive, with the role the
  hub gives them (owner or user);
- leaves signing in, signing out and setting up the first owner to the hub;
- answers the hub's own calls at /_studio/..., which the gateway never lets a browser reach,
  checking the hub's signed token (EdDSA, keys from the hub's /.well-known/jwks.json).

Without STUDIO_HUB nothing here is used.
"""

from __future__ import annotations

import base64
import json
import logging
import re
import sqlite3
import threading
import time
import urllib.request
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Annotated, Any, Literal
from urllib.parse import quote, unquote

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from . import __version__
from .config import Settings
from .db import connect, migrate, now, transaction
from .forms import MESSAGE_EXAMPLE
from .home import STATS as HOME_STATS
from .ids import new_id

log = logging.getLogger("pages")

SLUG = "pages"
NO_LOCAL_PASSWORD = "!"
"""The password hash of someone who can't sign in to Pages itself: they come from the hub."""

MANIFEST: dict[str, Any] = {
    "slug": SLUG,
    "name": "Pages",
    "version": __version__,
    "contract": 2,
    "roles": [{"id": "owner", "name": "Owner"}, {"id": "user", "name": "User"}],
    "default_role": "user",
    "port": 8080,
    # It loads the Demo module's sample business (demo.py).
    "demo": {"format": 1},
    "public_paths": [],
    "api_paths": [],
    # Contract 2: StudioHub's Home (design §7): figures, things needing attention, activity.
    "stats": [{**s, "link": f"/{SLUG}{s['link']}"} for s in HOME_STATS],
    "attention": True,
    "search": True,
    "events": [
        {"type": "site.published", "summary": "{site.name} published", "feed": True},
        # Visitors' messages are for owners here: on a site, authors can't read them.
        {
            "type": "message.received",
            "summary": "New message on {site.name} from {from}",
            "feed": True,
            "roles": ["owner"],
            "example": MESSAGE_EXAMPLE,
        },
    ],
    # Contract 2: no actions. Pages is where people arrive; a sale made on a site is invoiced
    # by Ledger, so automations start from Ledger's invoice.paid (design §6.5).
    "actions": [
        # StudioHub's "Bring in existing contacts" (F10): everyone who sent a message on any of
        # the account's sites. Pages keeps no people of its own, so there's no people.link.
        {
            "id": "people.list",
            "name": "List people",
            "input": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "after": {"type": "string", "maxLength": 320},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 500},
                },
            },
            "returns": ["people", "next"],
        }
    ],
}

_USERNAME = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
ASGIApp = Callable[[MutableMapping[str, Any], Any, Any], Awaitable[None]]


def valid_username(value: str) -> bool:
    """StudioHub account usernames: lowercase letters, digits and hyphens, DNS-safe."""
    return bool(_USERNAME.match(value)) and "--" not in value


def valid_account_id(value: str) -> bool:
    return value.startswith("acc_") and value[4:].isalnum() and len(value) <= 40


def _role(value: str) -> Literal["owner", "user"]:
    return "owner" if value == "owner" else "user"


# --------------------------------------------------------------------------- accounts

_ready: set[str] = set()
_ready_lock = threading.Lock()


def ensure_account(settings: Settings, username: str, library: Any) -> Settings:
    """The account's own settings, its folder and databases ready (once per process)."""
    if not valid_username(username):
        raise HTTPException(404, "No such account.")
    own = settings.for_account(username)
    key = str(own.data_dir)
    if key in _ready:
        return own
    with _ready_lock:
        if key not in _ready:
            from .frame import settle_all
            from .sites import seed_sample
            from .templates import register_starters

            own.data_dir.mkdir(parents=True, exist_ok=True)
            migrate(own)
            register_starters(own, library)
            seed_sample(own)
            settle_all(own, library)
            _ready.add(key)
    return own


# --------------------------------------------------------------------------- people


def upsert_user(main: sqlite3.Connection, hub_id: str, email: str, name: str, role: str) -> str:
    """Call inside a transaction. The person's row, created or brought up to date. Someone who
    already has a Pages login with the same email is linked to it."""
    email = email.strip().lower()
    row = main.execute("SELECT id FROM users WHERE hub_user_id = ?", (hub_id,)).fetchone()
    if row is None:
        row = main.execute("SELECT id FROM users WHERE email = ? COLLATE NOCASE", (email,)).fetchone()
    if row is not None:
        main.execute(
            "UPDATE users SET hub_user_id = ?, email = ?, name = ?, role = ?, active = 1 WHERE id = ?",
            (hub_id, email, name, _role(role), row["id"]),
        )
        found: str = row["id"]
        return found
    user_id = new_id("usr", 12)
    main.execute(
        "INSERT INTO users (id, email, name, password_hash, role, created_at, hub_user_id, active)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, 1)",
        (user_id, email or f"{hub_id}@studiohub.invalid", name, NO_LOCAL_PASSWORD, _role(role), now(), hub_id),
    )
    return user_id


def header_user(request: Request, settings: Settings) -> Any:
    """The person the gateway says this is, or 401 (`auth.current_user` calls this)."""
    from .auth import User

    hub_id = request.headers.get("x-studio-user", "")
    if not hub_id:
        raise HTTPException(401, "Open Pages from StudioHub.")
    email = request.headers.get("x-studio-email", "").strip().lower()
    name = unquote(request.headers.get("x-studio-name", ""))
    role = _role(request.headers.get("x-studio-role", "user"))
    csrf = request.headers.get("x-studio-csrf", "")
    conn = connect(settings.main_database)
    try:
        row = conn.execute(
            "SELECT id, email, name, role, active FROM users WHERE hub_user_id = ?", (hub_id,)
        ).fetchone()
        if row is None or (row["email"], row["name"], row["role"], row["active"]) != (email, name, role, 1):
            with transaction(conn):
                user_id = upsert_user(conn, hub_id, email, name, role)
        else:
            user_id = row["id"]
    finally:
        conn.close()
    return User(user_id, email, name, role, csrf)


# --------------------------------------------------------------------------- the gateway


def _problem(status: int, title: str, detail: str) -> Response:
    return JSONResponse({"type": "about:blank", "title": title, "status": status, "detail": detail},
                        status_code=status, media_type="application/problem+json")  # fmt: skip


class GatewayOnly:
    """Outermost layer. Requests must come from the gateway (/_studio/, the hub's own calls on
    the internal network, carry a signed token instead)."""

    def __init__(self, app: ASGIApp, gateway_ips: tuple[str, ...]) -> None:
        self.app = app
        self.gateway_ips = gateway_ips

    async def __call__(self, scope: MutableMapping[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        path: str = scope.get("path", "")
        peer = (scope.get("client") or ("", 0))[0]
        if path == "/_studio" or path.startswith("/_studio/") or peer in self.gateway_ips:
            return await self.app(scope, receive, send)
        response = _problem(403, "Open Pages from StudioHub", "This address only answers StudioHub's gateway.")
        await response(scope, receive, send)
        return None


# What the hub does instead: signing in and out, and setting up the first owner.
_HUB_DOES = re.compile(r"^/api/v1/auth/(setup|login|logout)$")


def install_scope(app: Any, settings: Settings) -> None:
    """Every request under the base path is for the account the gateway names: it gets that
    account's settings (and so its folder) as request.state.settings."""
    from starlette.concurrency import run_in_threadpool

    @app.middleware("http")  # type: ignore[untyped-decorator]
    async def account_scope(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        root = request.scope.get("root_path", "")
        path = request.url.path
        here = path[len(root) :] if root and path.startswith(root) else path
        if request.method == "POST" and _HUB_DOES.match(here):
            return _problem(409, "Managed in StudioHub", "Signing in and out is looked after in StudioHub.")
        username = request.headers.get("x-studio-account", "")
        if not valid_username(username) or not valid_account_id(request.headers.get("x-studio-account-id", "")):
            return _problem(404, "No account", "Open Pages from StudioHub.")
        request.state.settings = await run_in_threadpool(ensure_account, settings, username, app.state.library)
        return await call_next(request)


# --------------------------------------------------------------------------- the hub's signed calls


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _get_json(url: str, credential: str = "") -> dict[str, Any]:
    headers = {"Accept": "application/json"}
    if credential:
        headers["Authorization"] = f"Bearer {credential}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=10) as response:
        data: dict[str, Any] = json.loads(response.read())
        return data


class HubKeys:
    """The hub's public keys, fetched from its /.well-known/jwks.json and refreshed when a token
    names a key not seen yet (at most once a minute)."""

    def __init__(self, hub_url: str, fetch: Callable[[str], dict[str, Any]] | None = None) -> None:
        self.hub_url = hub_url
        self.fetch = fetch or _get_json
        self.keys: dict[str, Any] = {}
        self._fetched_at = -1e9

    def key(self, kid: str) -> Any:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

        if kid not in self.keys and time.monotonic() - self._fetched_at > 60:
            self._fetched_at = time.monotonic()
            try:
                document = self.fetch(f"{self.hub_url}/.well-known/jwks.json")
                self.keys = {
                    k["kid"]: Ed25519PublicKey.from_public_bytes(_unb64(k["x"]))
                    for k in document.get("keys", [])
                    if k.get("kty") == "OKP" and k.get("crv") == "Ed25519"
                }
            except Exception:
                log.warning("Couldn't fetch StudioHub's keys from %s", self.hub_url, exc_info=True)
        return self.keys.get(kid)

    def verify(self, token: str) -> dict[str, Any]:
        from cryptography.exceptions import InvalidSignature

        try:
            head, body, signature = token.split(".")
            header = json.loads(_unb64(head))
            claims: dict[str, Any] = json.loads(_unb64(body))
        except ValueError as exc:
            raise HTTPException(401, "Not a StudioHub token") from exc
        key = self.key(str(header.get("kid", ""))) if header.get("alg") == "EdDSA" else None
        if key is None:
            raise HTTPException(401, "Unknown signing key")
        try:
            key.verify(_unb64(signature), f"{head}.{body}".encode())
        except InvalidSignature as exc:
            raise HTTPException(401, "Bad signature") from exc
        if not isinstance(claims.get("exp"), int) or claims["exp"] < time.time() - 5:
            raise HTTPException(401, "Expired token")
        if claims.get("aud") != SLUG:
            raise HTTPException(401, "Token for another app")
        return claims


def report_started(settings: Settings, attempts: int = 12, wait: float = 5.0) -> None:
    """Tell the hub which version is running (best effort, in the background)."""
    if not settings.hub_url or not settings.app_credential:
        return
    body = json.dumps({"type": "started", "payload": {"version": __version__}}).encode()
    for attempt in range(attempts):
        request = urllib.request.Request(
            f"{settings.hub_url}/_hub/api/apps/{SLUG}/events", data=body, method="POST",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {settings.app_credential}"},
        )  # fmt: skip
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                response.read()
            return
        except (OSError, ValueError):
            if attempt + 1 < attempts:
                time.sleep(wait)
    log.info("Couldn't tell StudioHub this version started; carrying on")


class UserDocument(BaseModel):
    """What the hub sends for a person (SCIM-style names)."""

    model_config = ConfigDict(extra="ignore")
    id: Annotated[str, Field(min_length=1, max_length=100)]
    userName: Annotated[str, Field(min_length=3, max_length=320)]
    name: dict[str, str] = Field(default_factory=dict)
    active: bool = True
    role: str = "user"


class Provision(BaseModel):
    model_config = ConfigDict(extra="ignore")
    account_id: Annotated[str, Field(min_length=5, max_length=40)]


def studio_router(settings: Settings, keys: HubKeys, library: Any) -> APIRouter:
    """/_studio/...: called by the hub on the internal network, never through the gateway."""
    router = APIRouter(prefix="/_studio", include_in_schema=False)

    def hub_call(authorization: Annotated[str | None, Header()] = None) -> dict[str, Any]:
        token = (authorization or "").removeprefix("Bearer ").strip()
        if not token:
            raise HTTPException(401, "StudioHub's signed token is missing")
        return keys.verify(token)

    signed = [Depends(hub_call)]

    def account_db(account: str) -> sqlite3.Connection:
        return connect(ensure_account(settings, account, library).main_database)

    @router.get("/manifest")
    def manifest() -> dict[str, Any]:
        return MANIFEST

    @router.get("/accounts/{account}/stats", dependencies=signed)
    def stats(account: str) -> dict[str, Any]:
        """Figures for StudioHub's Home: the account's sites added up."""
        from . import home

        return {"stats": home.stats(ensure_account(settings, account, library))}

    @router.get("/accounts/{account}/search")
    def search(
        account: str,
        q: str = "",
        user: str = "",
        limit: int = 8,
        claims: dict[str, Any] = Depends(hub_call),  # noqa: B008  (a closure: Annotated can't name it)
    ) -> dict[str, Any]:
        """StudioHub's search everywhere: pages and posts on the sites this person works on."""
        from . import search as finding

        hub_id = str(claims.get("user") or "")
        if not hub_id or (user and user != hub_id):
            raise HTTPException(400, "The token names no person.")
        own = ensure_account(settings, account, library)
        main = connect(own.main_database)
        try:
            row = main.execute("SELECT id FROM users WHERE hub_user_id = ? AND active = 1", (hub_id,)).fetchone()
        finally:
            main.close()
        owner = claims.get("role") == "owner"
        if row is None and not owner:
            return {"results": []}
        found = finding.find(own, q[:100], row["id"] if row else None, owner, max(1, min(limit, 20)),
                             settings.base_path)  # fmt: skip
        return {"results": found}

    @router.get("/accounts/{account}/attention")
    def attention(
        account: str,
        user: str = "",
        claims: dict[str, Any] = Depends(hub_call),  # noqa: B008  (a closure: Annotated can't name it)
    ) -> dict[str, Any]:
        """Unread messages on the sites this person may read them. The token says who's asking."""
        from . import home

        hub_id = str(claims.get("user") or "")
        if not hub_id or (user and user != hub_id):
            raise HTTPException(400, "The token names no person.")
        own = ensure_account(settings, account, library)
        main = connect(own.main_database)
        try:
            row = main.execute("SELECT id FROM users WHERE hub_user_id = ? AND active = 1", (hub_id,)).fetchone()
        finally:
            main.close()
        owner = claims.get("role") == "owner"
        if row is None and not owner:
            return {"items": []}
        return {"items": home.attention(own, row["id"] if row else None, owner, settings.base_path)}

    @router.post("/accounts/{account}/actions/{action}", dependencies=signed)
    def do_action(account: str, action: str, body: dict[str, Any]) -> dict[str, Any]:
        """Contract 2 actions. Only `people.list`, which reads and changes nothing, so a repeat
        under the same Idempotency-Key is the same answer anyway."""
        from . import bringin

        if action != "people.list":
            raise HTTPException(404, f"Pages has no action {action!r}")
        return bringin.people_list(ensure_account(settings, account, library), body)

    @router.get("/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "version": __version__}

    @router.post("/accounts/{account}/provision", dependencies=signed)
    def provision(account: str, body: Provision) -> dict[str, Any]:
        if not valid_account_id(body.account_id):
            raise HTTPException(422, "Not an account id")
        ensure_account(settings, account, library)
        return {"account": account, "provisioned": True}

    # The Demo module's sample business (demo.py; StudioHub README "Demo accounts").

    @router.get("/accounts/{account}/demo", dependencies=signed)
    def demo_status(account: str) -> dict[str, Any]:
        from . import demo

        return {"empty": demo.is_empty(ensure_account(settings, account, library)), "format": demo.FORMAT}

    @router.post("/accounts/{account}/demo/load", dependencies=signed)
    def demo_load(account: str, body: dict[str, Any]) -> dict[str, Any]:
        """Makes the account's sample site. Without `replace` the account must be empty."""
        from . import demo

        own = ensure_account(settings, account, library)
        if body.get("replace"):
            demo.clear(own)
        elif not demo.is_empty(own):
            raise HTTPException(409, "This account already has a site")
        try:
            from .libraries import for_account

            return demo.load(own, for_account(library, own), body)
        except (demo.DemoError, KeyError, TypeError, ValueError, sqlite3.IntegrityError) as exc:
            demo.clear(own)  # the account was empty (or cleared): leave it that way
            raise HTTPException(422, f"The sample data isn't valid: {exc}") from exc

    @router.post("/accounts/{account}/deprovision", status_code=204, dependencies=signed)
    def deprovision(account: str) -> Response:
        return Response(status_code=204)  # the hub stops sending anyone; the data stays

    @router.put("/accounts/{account}/users/{user_id}", dependencies=signed)
    def put_user(account: str, user_id: str, body: UserDocument) -> dict[str, Any]:
        conn = account_db(account)
        try:
            with transaction(conn):
                local_id = upsert_user(conn, user_id, body.userName, body.name.get("formatted", ""), body.role)
                if not body.active:
                    conn.execute("UPDATE users SET active = 0 WHERE id = ?", (local_id,))
        finally:
            conn.close()
        return {"id": local_id}

    @router.delete("/accounts/{account}/users/{user_id}", status_code=204, dependencies=signed)
    def delete_user(account: str, user_id: str) -> Response:
        """Their access is gone (the gateway already refuses them); their row stays."""
        conn = account_db(account)
        try:
            with transaction(conn):
                conn.execute("UPDATE users SET active = 0 WHERE hub_user_id = ?", (user_id,))
        finally:
            conn.close()
        return Response(status_code=204)

    @router.post("/accounts/{account}/sessions/revoke", status_code=204, dependencies=signed)
    def revoke(account: str) -> Response:
        return Response(status_code=204)  # nothing cached per person: the gateway checks every request

    @router.post("/accounts/{account}/sync", dependencies=signed)
    def sync(account: str) -> dict[str, Any]:
        if not settings.hub_url or not settings.app_credential:
            raise HTTPException(409, "STUDIO_HUB_URL and STUDIO_APP_CREDENTIAL aren't set")
        listed = _get_json(
            f"{settings.hub_url}/_hub/api/apps/{SLUG}/accounts/{quote(account)}/users", settings.app_credential
        )
        people = [UserDocument.model_validate(u) for u in listed.get("users", [])]
        conn = account_db(account)
        try:
            with transaction(conn):
                for person in people:
                    upsert_user(conn, person.id, person.userName, person.name.get("formatted", ""), person.role)
                keep = [p.id for p in people]
                marks = ",".join("?" * len(keep)) or "''"
                conn.execute(
                    f"UPDATE users SET active = 0 WHERE hub_user_id IS NOT NULL AND hub_user_id NOT IN ({marks})", keep
                )
        finally:
            conn.close()
        return {"users": len(people)}

    @router.get("/accounts/{account}/local-users", dependencies=signed)
    def local_users(account: str) -> dict[str, Any]:
        """People who sign in with a Pages password, for the hub to move over. Never their
        password hashes."""
        conn = account_db(account)
        try:
            rows = conn.execute(
                "SELECT id, email, name, role FROM users WHERE password_hash != ? ORDER BY created_at",
                (NO_LOCAL_PASSWORD,),
            ).fetchall()
        finally:
            conn.close()
        return {"data": [dict(r) for r in rows]}

    @router.delete("/accounts/{account}/local-users/{local_id}", status_code=204, dependencies=signed)
    def delete_local(account: str, local_id: str) -> Response:
        """They've chosen a StudioHub password: their Pages login goes, their row stays."""
        conn = account_db(account)
        try:
            with transaction(conn):
                changed = conn.execute(
                    "UPDATE users SET password_hash = ? WHERE id = ?", (NO_LOCAL_PASSWORD, local_id)
                ).rowcount
                if changed:
                    conn.execute("DELETE FROM sessions WHERE user_id = ?", (local_id,))
        finally:
            conn.close()
        return Response(status_code=204 if changed else 404)

    return router
