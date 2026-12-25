from fastapi.testclient import TestClient


def _page(client: TestClient, site_id: str, page_id: str) -> dict:  # type: ignore[type-arg]
    r = client.get(f"/api/v1/sites/{site_id}/pages/{page_id}")
    assert r.status_code == 200
    return r.json()  # type: ignore[no-any-return]


def test_create_rename_and_delete_pages(client: TestClient, site_id: str) -> None:
    base = f"/api/v1/sites/{site_id}/pages"
    r = client.post(base, json={"title": "Our Services & Prices"})
    assert r.status_code == 201
    page = r.json()
    assert page["slug"] == "/our-services-prices" and page["status"] == "draft"
    # It starts with the home page's navigation and footer, and a page header with its title.
    assert [s["component"] for s in page["sections"]] == ["core/nav", "core/page-header", "core/footer"]
    assert page["sections"][1]["values"] == {"heading": "Our Services & Prices"}
    second = client.post(base, json={"title": "Our services, prices"}).json()
    assert second["slug"] == "/our-services-prices-2"

    assert client.post(base, json={"title": "X", "slug": "/about"}).status_code == 409
    assert client.patch(f"{base}/{page['id']}", json={"slug": "/Bad Slug"}).status_code == 409
    renamed = client.patch(f"{base}/{page['id']}", json={"title": "Services", "slug": "/services"}).json()
    assert renamed["title"] == "Services" and renamed["slug"] == "/services"

    assert client.delete(f"{base}/home").status_code == 409  # the home page
    assert client.delete(f"{base}/{page['id']}").status_code == 204
    assert client.get(f"{base}/{page['id']}").status_code == 404


def test_duplicate_and_order_pages(client: TestClient, site_id: str) -> None:
    base = f"/api/v1/sites/{site_id}/pages"
    copy = client.post(f"{base}/features/duplicate").json()
    assert copy["slug"] == "/features-copy" and copy["title"] == "Features (copy)"
    assert len(copy["sections"]) == len(_page(client, site_id, "features")["sections"])
    ids = [p["id"] for p in client.get(base).json()]
    assert ids[2] == copy["id"]  # right after the original
    reordered = list(reversed(ids))
    assert client.put(f"{base}/order", json={"ids": reordered}).status_code == 204
    assert [p["id"] for p in client.get(base).json()] == reordered
    assert client.put(f"{base}/order", json={"ids": reordered[:-1]}).status_code == 409


def test_add_edit_move_copy_and_delete_sections(client: TestClient, site_id: str) -> None:
    pages = f"/api/v1/sites/{site_id}/pages"
    secs = f"/api/v1/sites/{site_id}/sections"
    about = _page(client, site_id, "about")
    assert len(about["sections"]) == 4

    r = client.post(f"{pages}/about/sections", json={"component": "core/hero", "variant": "centered", "position": 1})
    assert r.status_code == 201
    hero = r.json()
    assert hero["values"]["heading"] == "Your headline here"  # the component's default is stored
    ids = [s["id"] for s in _page(client, site_id, "about")["sections"]]
    assert ids[1] == hero["id"]

    assert client.post(f"{pages}/about/sections", json={"component": "core/nope"}).status_code == 422
    assert client.post(f"{pages}/about/sections", json={"component": "core/hero", "variant": "x"}).status_code == 422

    edited = client.patch(f"{secs}/{hero['id']}", json={"values": {"heading": "Hello <b>there</b>"}}).json()
    assert edited["values"]["heading"] == "Hello <b>there</b>"
    html = client.get(f"/api/v1/sites/{site_id}/preview/about").text
    assert "Hello &lt;b&gt;there&lt;/b&gt;" in html
    assert client.patch(f"{secs}/{hero['id']}", json={"clear_variant": True}).json()["variant"] is None

    new_order = list(reversed(ids))
    assert client.put(f"{pages}/about/sections/order", json={"ids": new_order}).status_code == 204
    assert [s["id"] for s in _page(client, site_id, "about")["sections"]] == new_order

    copied = client.post(f"{secs}/{hero['id']}/copy", json={}).json()
    after = [s["id"] for s in _page(client, site_id, "about")["sections"]]
    assert after[after.index(hero["id"]) + 1] == copied["id"]
    to_home = client.post(f"{secs}/{hero['id']}/copy", json={"page_id": "home"}).json()
    assert _page(client, site_id, "home")["sections"][-1]["id"] == to_home["id"]

    assert client.delete(f"{secs}/{copied['id']}").status_code == 204
    assert len(_page(client, site_id, "about")["sections"]) == 5


def test_huge_values_are_refused(client: TestClient, site_id: str) -> None:
    section = _page(client, site_id, "about")["sections"][1]
    r = client.patch(f"/api/v1/sites/{site_id}/sections/{section['id']}", json={"values": {"body": "x" * 300_000}})
    assert r.status_code == 409


def test_draft_preview_uses_what_is_on_screen(client: TestClient, site_id: str) -> None:
    body = {"page": "about", "sections": [{"id": "sec_1", "component": "core/text", "values": {"body": "**Draft**"}}]}
    r = client.post(f"/api/v1/sites/{site_id}/preview", json=body)
    assert r.status_code == 200
    assert "<strong>Draft</strong>" in r.text and 'data-ps-section="sec_1"' in r.text
    assert "default-src 'none'" in r.headers["content-security-policy"]
    saved = client.post(f"/api/v1/sites/{site_id}/preview", json={"page": "about"}).text
    assert "About Lumen" in saved


def test_assets_are_listed(client: TestClient, site_id: str) -> None:
    assets = client.get(f"/api/v1/sites/{site_id}/assets").json()
    hero = next(a for a in assets if a["path"] == "assets/hero.webp")
    assert hero["image"] is True


def test_deleting_several_pages(client: TestClient, site_id: str) -> None:
    base = f"/api/v1/sites/{site_id}"

    def ids() -> set[str]:
        return {p["id"] for p in client.get(f"{base}/pages").json()}

    blog = client.post(f"{base}/collections", json={"preset": "blog", "name": "News", "path": "/news"}).json()
    listed = {p["id"]: p for p in client.get(f"{base}/pages").json()}
    assert listed[blog["indexPage"]]["used_by"] == listed[blog["itemPage"]]["used_by"] == "News"
    assert "used_by" not in listed["about"]
    extra = [client.post(f"{base}/pages", json={"title": f"Extra {n}"}).json()["id"] for n in range(3)]
    site = client.get(f"{base}/globals").json()
    values = site.get("globals") or site.get("values") or site
    nav = [{"label": "Extra", "page": extra[0]}, {"label": "About", "page": "about"}]
    assert client.put(f"{base}/globals", json={"value": {**values, "nav": nav}}).status_code == 200

    # One that has to stay keeps them all.
    before = ids()
    for bad in ("home", blog["indexPage"], blog["itemPage"]):
        r = client.post(f"{base}/pages/delete", json={"ids": [extra[0], bad]})
        assert r.status_code == 409, r.text
    assert client.post(f"{base}/pages/delete", json={"ids": [extra[0], "pg_none"]}).status_code == 404
    assert client.post(f"{base}/pages/delete", json={"ids": []}).status_code == 422
    assert ids() == before

    assert client.post(f"{base}/pages/delete", json={"ids": [*extra, extra[0]]}).status_code == 204
    assert ids() == before - set(extra)
    left = client.get(f"{base}/globals").json()
    assert "Extra" not in str(left) and "About" in str(left)  # the menu entry went with it

    # Without the collection its pages are ordinary ones.
    client.delete(f"{base}/collections/{blog['id']}")
    pair = [blog["indexPage"], blog["itemPage"]]
    assert client.post(f"{base}/pages/delete", json={"ids": pair}).status_code == 204
