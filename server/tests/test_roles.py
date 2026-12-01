"""Per-site roles (0.20): owners, and managers, editors and authors of each site."""

import io
from typing import Any

from conftest import sign_in_as
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from PIL import Image

from studioapps.pages import access
from studioapps.pages.config import Settings


def _api(site_id: str) -> str:
    return f"/api/v1/sites/{site_id}"


def _blog(client: TestClient, site_id: str) -> dict[str, Any]:
    blog = client.post(f"{_api(site_id)}/collections", json={"preset": "blog"}).json()
    return blog  # type: ignore[no-any-return]


def _png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (8, 8), "teal").save(out, "PNG")
    return out.getvalue()


def test_people_see_only_the_sites_theyve_been_given(client: TestClient, settings: Settings, site_id: str) -> None:
    sign_in_as(client, settings, None)
    assert client.get("/api/v1/sites").json() == []
    assert client.get(_api(site_id)).status_code == 404
    assert client.get(f"{_api(site_id)}/pages").status_code == 404
    assert client.get(f"/site/{site_id}/").status_code == 404  # nor its preview
    assert client.post("/api/v1/sites", json={"template": "x"}).status_code == 403


def test_authors_write_their_own_posts(client: TestClient, settings: Settings, site_id: str) -> None:
    api = _api(site_id)
    blog = _blog(client, site_id)
    theirs = client.post(f"{api}/collections/{blog['id']}/items", json={"values": {"title": "Editor's post"}}).json()
    home = next(p for p in client.get(f"{api}/pages").json() if p["slug"] == "/")

    me = sign_in_as(client, settings, "author", site_id)
    assert client.get(api).json()["role"] == "author"
    assert [s["role"] for s in client.get("/api/v1/sites").json()] == ["author"]
    mine = client.post(f"{api}/collections/{blog['id']}/items", json={"values": {"title": "My post"}})
    assert mine.status_code == 201 and mine.json()["createdBy"] == me
    post = mine.json()["id"]
    assert client.patch(f"{api}/items/{post}", json={"values": {"title": "My better post"}}).status_code == 200
    assert client.put(f"{api}/items/{post}/hold", json={"hold": True}).status_code == 200

    # Publishing is an editor's.
    r = client.patch(f"{api}/items/{post}", json={"status": "published"})
    assert r.status_code == 403 and "editor" in r.json()["detail"]
    assert client.patch(f"{api}/items/{post}", json={"published_at": "2026-12-01"}).status_code == 403
    assert client.post(f"{api}/publish").status_code == 403
    # Other people's posts, pages and settings aren't theirs.
    assert client.patch(f"{api}/items/{theirs['id']}", json={"values": {"title": "Mine now"}}).status_code == 403
    assert client.delete(f"{api}/items/{theirs['id']}").status_code == 403
    assert client.patch(f"{api}/pages/{home['id']}", json={"title": "Hi"}).status_code == 403
    assert client.post(f"{api}/pages", json={"title": "Mine", "slug": "/mine"}).status_code == 403
    assert client.post(f"{api}/redirects", json={"from": "/a", "to": "/"}).status_code == 403
    # Visitors' messages and the site's settings stay out of sight.
    assert client.get(f"{api}/messages").status_code == 403
    assert client.get(f"{api}/mail").status_code == 403
    assert client.get(f"{api}/members").status_code == 403
    # Reading the site, previewing and uploading images is fine.
    assert client.get(f"{api}/pages").status_code == 200 and client.get(f"/site/{site_id}/").status_code == 200
    up = client.post(f"{api}/media", files={"file": ("dot.png", _png(), "image/png")})
    assert up.status_code in (200, 201), up.text
    assert client.delete(f"{api}/items/{post}").status_code == 204


def test_editors_edit_and_publish(client: TestClient, settings: Settings, site_id: str) -> None:
    api = _api(site_id)
    sign_in_as(client, settings, "editor", site_id)
    home = next(p for p in client.get(f"{api}/pages").json() if p["slug"] == "/")
    assert client.patch(f"{api}/pages/{home['id']}", json={"title": "Welcome"}).status_code == 200
    assert client.post(f"{api}/publish").status_code == 200
    assert client.get(f"{api}/messages").status_code == 200
    assert client.put(f"{api}/theme", json={"value": {}}).status_code == 403
    assert client.post(f"{api}/collections", json={"preset": "blog"}).status_code == 403
    members = client.get(f"{api}/members").json()
    assert members["you"] == "editor" and [m["role"] for m in members["members"]] == ["owner", "editor"]
    assert client.put(f"{api}/members/{members['members'][0]['id']}", json={"role": "author"}).status_code == 403


def test_managers_run_their_site(client: TestClient, settings: Settings, site_id: str) -> None:
    api = _api(site_id)
    other = client.post("/api/v1/people", json={"email": "ana@example.com", "password": "a long password!"}).json()
    sign_in_as(client, settings, "manager", site_id, email="max@example.com")
    assert client.post(f"{api}/collections", json={"preset": "blog"}).status_code == 201
    # The people they can give the site to: names and emails, no more.
    listed = client.get("/api/v1/people").json()
    assert {p["email"] for p in listed} >= {"ana@example.com", "max@example.com"}
    assert set(listed[0]) == {"id", "name", "email", "role"}
    r = client.put(f"{api}/members/{other['id']}", json={"role": "author"})
    assert r.status_code == 200 and {m["email"]: m["role"] for m in r.json()["members"]}["ana@example.com"] == "author"
    assert client.delete(f"{api}/members/{other['id']}").status_code == 200
    owner_id = next(p["id"] for p in listed if p["role"] == "owner")
    assert client.put(f"{api}/members/{owner_id}", json={"role": "author"}).status_code == 409
    # The install's people, templates and packs are the owners'.
    assert (
        client.post("/api/v1/people", json={"email": "z@example.com", "password": "a long password!"}).status_code
        == 403
    )
    assert client.delete(f"/api/v1/people/{other['id']}").status_code == 403
    assert client.post("/api/v1/sites", json={"template": "x"}).status_code == 403


def test_owners_look_after_the_installs_people(client: TestClient, site_id: str) -> None:
    me = client.get("/api/v1/auth/me").json()["user"]
    assert client.post("/api/v1/people", json={"email": "bad", "password": "a long password!"}).status_code in (
        409,
        422,
    )
    assert client.post("/api/v1/people", json={"email": "ana@example.com", "password": "short"}).status_code in (
        409,
        422,
    )
    ana = client.post(
        "/api/v1/people", json={"email": "ana@example.com", "name": "Ana", "password": "a long password!"}
    )
    assert ana.status_code == 201 and ana.json()["sites"] == []
    again = client.post("/api/v1/people", json={"email": "ANA@example.com", "password": "a long password!"})
    assert again.status_code == 409
    aid = ana.json()["id"]
    client.put(f"{_api(site_id)}/members/{aid}", json={"role": "editor"})
    listed = {p["email"]: p for p in client.get("/api/v1/people").json()}
    assert listed["ana@example.com"]["sites"][0]["role"] == "editor"
    # The last owner stays one; someone made an owner has every site anyway.
    assert client.patch(f"/api/v1/people/{me['id']}", json={"role": "user"}).status_code == 409
    assert client.delete(f"/api/v1/people/{me['id']}").status_code == 409
    made = client.patch(f"/api/v1/people/{aid}", json={"role": "owner", "name": "Ana B"}).json()
    assert made["role"] == "owner" and made["name"] == "Ana B" and made["sites"] == []
    assert client.patch(f"/api/v1/people/{me['id']}", json={"role": "user"}).status_code == 200
    client.patch(f"/api/v1/people/{me['id']}", json={"role": "owner"})  # no longer an owner: refused
    assert client.delete(f"/api/v1/people/{aid}").status_code == 403


def test_every_rule_names_a_real_route(settings: Settings) -> None:
    """A typo in access.py would quietly let a change through: every rule must match a route."""
    from studioapps.pages.app import create_app

    app = create_app(settings)
    found: set[tuple[str, str]] = set()

    def walk(routes: Any) -> None:
        for r in routes:
            if isinstance(r, APIRoute):
                found.update((m, r.path.removeprefix("/api/v1")) for m in r.methods)
            if (inner := getattr(r, "original_router", None)) is not None:
                walk(inner.routes)

    walk(app.routes)
    assert access.MANAGER_ONLY - found == set()
    assert access.AUTHOR_MAY - found == set()
    # Every change on a site is placed: manager only, or editors' (and maybe authors').
    changes = {(m, p) for m, p in found if p.startswith("/sites/{site_id}") and m not in ("GET", "HEAD")}
    assert changes & access.MANAGER_ONLY & access.AUTHOR_MAY == set()
