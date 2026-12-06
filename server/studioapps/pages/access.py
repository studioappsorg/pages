"""Who can do what on each site (0.20).

The install has owners and users (from StudioHub, owners and users there too). Owners can do
everything, on every site. Users see only the sites they've been given, each with a role:

- **Manager**: everything on that site, its settings, connections, email and domain, and who
  else works on it. Not other sites, the install's people, templates or section packs.
- **Editor**: pages, posts, media, menus, redirects and messages, and publishing.
- **Author**: writes posts and uploads images. Their own posts only, and never published by them:
  an editor or manager publishes. They can't read visitors' messages.

The rules are here, in one place, as the routes' paths: `site_access` runs before every route
with a `{site_id}` (the routers depend on it) and turns away what the person's role can't do.
"""

from __future__ import annotations

import sqlite3
from typing import Annotated, Literal

from fastapi import Depends, HTTPException, Request

from .auth import User, current_user
from .config import Settings
from .db import connect

SiteRole = Literal["owner", "manager", "editor", "author"]
ROLES: tuple[SiteRole, ...] = ("manager", "editor", "author")
"""The roles a user can be given on a site, most first ("owner" is the install's own)."""

_RANK = {"author": 1, "editor": 2, "manager": 3, "owner": 4}

_SITE = "/sites/{site_id}"

MANAGER_ONLY: frozenset[tuple[str, str]] = frozenset(
    (method, _SITE + path)
    for method, path in (
        ("POST", "/activate"), ("POST", "/activate/plan"), ("POST", "/export"),
        ("POST", "/collections"), ("PATCH", "/collections/{collection_id}"),
        ("DELETE", "/collections/{collection_id}"),
        ("POST", "/connections"), ("PUT", "/connections/{name}"), ("DELETE", "/connections/{name}"),
        ("POST", "/connections/{name}/try"), ("PUT", "/connections-options"),
        ("PUT", "/domain"), ("DELETE", "/domain"), ("POST", "/domain/check"),
        ("PUT", "/globals/schema"), ("PUT", "/theme"), ("POST", "/theme/check"),
        ("POST", "/fonts"), ("POST", "/fonts/upload"),
        ("PUT", "/integrations/{app}"), ("POST", "/integrations/{app}/check"),
        ("PUT", "/mail"), ("POST", "/mail/test"),
        ("PUT", "/packs/{pack_id}"), ("PUT", "/publishing"),
        ("POST", "/builder/open"), ("POST", "/builder/preview"), ("POST", "/builder/element"),
        ("PUT", "/builder/fields"), ("POST", "/builder/save"), ("DELETE", "/builder/layout"),
        ("PUT", "/hooks"), ("POST", "/hooks/try"),
        ("PUT", "/members/{user_id}"), ("DELETE", "/members/{user_id}"),
        ("DELETE", "/visitors/{visitor_id}"),
    )
)  # fmt: skip
"""Changes only a site's managers (and owners) can make."""

AUTHOR_MAY: frozenset[tuple[str, str]] = frozenset(
    (method, _SITE + path)
    for method, path in (
        ("POST", "/collections/{collection_id}/items"),
        ("PATCH", "/items/{item_id}"), ("DELETE", "/items/{item_id}"),
        ("POST", "/media"), ("POST", "/preview"), ("POST", "/preview/item"),
        ("PUT", "/{kind}/{target}/hold"), ("POST", "/{kind}/{target}/versions/{version_id}/restore"),
    )
)  # fmt: skip
"""The only changes authors can make (on their own posts, `_own_post` checks)."""

AUTHOR_CANT_SEE: tuple[str, ...] = (
    _SITE + "/messages", _SITE + "/mail", _SITE + "/connections", _SITE + "/integrations", _SITE + "/domain",
    _SITE + "/hooks", _SITE + "/members", _SITE + "/visits/recent",
)  # fmt: skip
"""What authors can't read: visitors' messages and visits, and settings they can't change."""

PREVIEW_CALLS = frozenset({"/site/{site_id}/_ps/api/{name}/{path:path}", "/site/{site_id}/_ps/form"})
"""Posts the preview makes as any visitor would (a connection's data, a contact form)."""


def site_role(conn: sqlite3.Connection, user: User, site_id: str) -> SiteRole | None:
    """The person's role on the site, or None when it isn't theirs to see."""
    if user.is_owner:
        return "owner"
    row = conn.execute("SELECT role FROM site_members WHERE site_id = ? AND user_id = ?", (site_id, user.id)).fetchone()
    return row["role"] if row else None


def at_least(role: SiteRole | None, wanted: SiteRole) -> bool:
    return role is not None and _RANK[role] >= _RANK[wanted]


def _route_path(request: Request) -> str:
    """The matched route's path, as written in its module: `/sites/{site_id}/…` for the API (whose
    `/api/v1` prefix comes from where it's included, and the hub's base path from where it's mounted)."""
    route = request.scope.get("route")
    path = str(getattr(route, "path_format", None) or getattr(route, "path", "") or "")
    return path.removeprefix("/api/v1")


def _own_post(settings: Settings, site_id: str, request: Request, user: User) -> bool:
    """Whether the post (item) the request is about is the author's own."""
    from .sites import site_db

    params = request.path_params
    item_id = params.get("item_id") or (params.get("target") if params.get("kind") in ("item", "items") else None)
    if item_id is None:
        return params.get("kind") is None  # creating a post, uploading, previewing
    with site_db(settings, site_id) as conn:
        row = conn.execute("SELECT created_by FROM items WHERE id = ?", (item_id,)).fetchone()
    return row is not None and row["created_by"] == user.id


async def site_access(request: Request, user: Annotated[User, Depends(current_user)]) -> User:
    """Signed in, and, on a site's routes, allowed this by their role there (else 404 or 403)."""
    site_id = request.path_params.get("site_id")
    if site_id is None:
        return user
    settings: Settings = getattr(request.state, "settings", None) or request.app.state.settings
    conn = connect(settings.main_database)
    try:
        role = site_role(conn, user, str(site_id))
    finally:
        conn.close()
    if role is None:
        raise HTTPException(404, "No such site")
    request.state.site_role = role
    if role in ("owner", "manager"):
        return user
    method, path = request.method, _route_path(request)
    if method in ("GET", "HEAD"):
        if role == "author" and path.startswith(AUTHOR_CANT_SEE):
            raise HTTPException(403, "Authors can't see this. Ask the site's manager.")
        return user
    if path in PREVIEW_CALLS:
        return user
    if (method, path) in MANAGER_ONLY:
        raise HTTPException(403, "Only the site's managers can do that.")
    if role == "editor":
        return user
    if (method, path) not in AUTHOR_MAY or not _own_post(settings, str(site_id), request, user):
        raise HTTPException(403, "Authors can write and change their own posts only.")
    if method == "PATCH" and "item_id" in request.path_params:
        body = await request.json()
        if isinstance(body, dict) and (body.get("status") == "published" or body.get("published_at")):
            raise HTTPException(403, "An editor publishes authors' posts. Save it, and let them know it's ready.")
    return user


SiteUser = Annotated[User, Depends(site_access)]


def role_of(request: Request) -> SiteRole:
    """The role site_access found for this request ("owner" on routes without a site)."""
    role: SiteRole = getattr(request.state, "site_role", "owner")
    return role
