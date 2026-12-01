"""Redirects (0.19)."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from studioapps.pages import redirects
from studioapps.pages.config import Settings
from studioapps.pages.publish import public_dir
from studioapps.pages.sitehost import serve


def _api(site_id: str) -> str:
    return f"/api/v1/sites/{site_id}"


def _page(client: TestClient, site_id: str, slug: str) -> dict:  # type: ignore[type-arg]
    return next(p for p in client.get(f"{_api(site_id)}/pages").json() if p["slug"] == slug)  # type: ignore[no-any-return]


def test_addresses_are_cleaned() -> None:
    assert redirects.clean_path("old/page/") == "/old/page" and redirects.clean_path("/a//b?x=1#top") == "/a/b"
    assert redirects.clean_target("https://example.com/x") == "https://example.com/x"
    for bad in ("/a/../b", "/a b", "javascript:alert(1)", "/<x>"):
        with pytest.raises(redirects.RedirectError):
            redirects.clean_target(bad)


def test_a_live_page_that_moves_leaves_a_redirect(client: TestClient, settings: Settings, site_id: str) -> None:
    api = _api(site_id)
    about = _page(client, site_id, "/about")
    client.patch(f"{api}/pages/{about['id']}", json={"slug": "/about-us"})
    assert client.get(f"{api}/redirects").json() == []  # never published: nothing to keep
    client.patch(f"{api}/pages/{about['id']}", json={"slug": "/about"})
    client.post(f"{api}/publish")
    client.patch(f"{api}/pages/{about['id']}", json={"slug": "/about-us"})
    client.patch(f"{api}/pages/{about['id']}", json={"slug": "/company"})
    listed = client.get(f"{api}/redirects").json()
    # Chains are kept short: both old addresses go straight to the new one.
    assert sorted((r["from"], r["to"], r["kind"]) for r in listed) == [
        ("/about", "/company", "auto"), ("/about-us", "/company", "auto"),
    ]  # fmt: skip
    # The preview follows them as the site will.
    r = client.get(f"/site/{site_id}/about", follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == f"/site/{site_id}/company"

    client.post(f"{api}/publish")
    out = public_dir(settings, site_id)
    assert json.loads((out / "_ps/redirects.json").read_text()) == {"/about": "/company", "/about-us": "/company"}
    assert "/about /company/ 301" in (out / "_redirects").read_text()
    stub = (out / "about/index.html").read_text()
    assert (
        '<meta http-equiv="refresh" content="0; url=../company/">' in stub and 'name="robots" content="noindex"' in stub
    )
    # Pages' own hosting answers with a permanent redirect.
    folder = str(settings.data_dir)
    moved = serve(folder, site_id, "GET", "/about/")
    assert moved.status_code == 301 and moved.headers["location"] == "/company/"
    assert serve(folder, site_id, "GET", "/company/").status_code == 200

    # Moving back drops the redirect from the address it takes again.
    client.patch(f"{api}/pages/{about['id']}", json={"slug": "/about"})
    assert sorted((r["from"], r["to"]) for r in client.get(f"{api}/redirects").json()) == [
        ("/about-us", "/about"), ("/company", "/about"),
    ]  # fmt: skip


def test_your_own_redirects(client: TestClient, settings: Settings, site_id: str) -> None:
    api = _api(site_id)
    r = client.post(f"{api}/redirects", json={"from": "/old-site/dials.php", "to": "/features"})
    assert r.status_code == 201 and r.json() == {"from": "/old-site/dials.php", "to": "/features", "shadowed": False}
    client.post(f"{api}/redirects", json={"from": "/shop", "to": "https://shop.example.com/"})
    assert client.post(f"{api}/redirects", json={"from": "/", "to": "/features"}).status_code == 422
    assert client.post(f"{api}/redirects", json={"from": "/x", "to": "javascript:alert(1)"}).status_code == 422
    shadowed = client.post(f"{api}/redirects", json={"from": "/pricing", "to": "/features"}).json()
    assert shadowed["shadowed"] is (any(p["slug"] == "/pricing" for p in client.get(f"{api}/pages").json()))
    client.post(f"{api}/publish")
    out = public_dir(settings, site_id)
    table = json.loads((out / "_ps/redirects.json").read_text())
    assert table["/old-site/dials.php"] == "/features" and table["/shop"] == "https://shop.example.com/"
    assert not (out / "old-site/dials.php").exists()  # an old file's address: no page written there
    assert (
        '<meta http-equiv="refresh" content="0; url=https://shop.example.com/">'
        in (out / "shop/index.html").read_text()
    )
    folder = str(settings.data_dir)
    assert serve(folder, site_id, "GET", "/old-site/dials.php").headers["location"] == "/features/"
    assert client.delete(f"{api}/redirects", params={"from": "/shop"}).status_code == 204
    assert client.delete(f"{api}/redirects", params={"from": "/shop"}).status_code == 404


def test_items_and_collections_that_move(client: TestClient, site_id: str) -> None:
    api = _api(site_id)
    blog = client.post(f"{api}/collections", json={"preset": "blog", "name": "Notes", "path": "/notes"}).json()
    item = client.post(f"{api}/collections/{blog['id']}/items", json={"values": {"title": "First"}}).json()
    client.patch(f"{api}/items/{item['id']}", json={"status": "published", "published_at": "2026-01-01"})
    client.post(f"{api}/publish")
    client.patch(f"{api}/items/{item['id']}", json={"slug": "the-first"})
    client.patch(f"{api}/collections/{blog['id']}", json={"path": "/journal"})
    found = {(r["from"], r["to"]) for r in client.get(f"{api}/redirects").json()}
    assert found == {("/notes/first", "/journal/the-first"), ("/notes/the-first", "/journal/the-first")}
    assert Path  # (kept for the type checker)
