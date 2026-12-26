"""0.47: Shop on a site: its products, the cart, the site's look for the checkout, and keeping up."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from studioapps.pages import integrations, shop, sites
from studioapps.pages.config import Settings
from studioapps.pages.db import site_folder
from studioapps.pages.sitehost import PublishedSites

SHOP = "https://shop.example.com"
STORE = f"{SHOP}/store"
PIC, DARK, WRITTEN = "pic_01" + "A" * 24, "pic_01" + "B" * 24, "pic_01" + "C" * 24
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 "


def picture(id_: str, alt: str = "") -> dict[str, Any]:
    return {"id": id_, "url": f"{STORE}/pic/{id_}/1200.webp", "width": 1200, "height": 800, "alt": alt, "dark": None,
            "srcset": f"{STORE}/pic/{id_}/320.webp 320w, {STORE}/pic/{id_}/1200.webp 1200w"}  # fmt: skip


class FakeShop:
    """Shop 0.1, as it answers."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, Any]] = []
        self.down = False
        self.sites: list[dict[str, Any]] = []
        self.products = [
            {"id": "prd_1", "slug": "natal-report", "name": "Natal Report", "summary": "Your chart, written for you.",
             "category": "Reports", "label": "New", "price": 7900, "price_text": "$79", "status": "live", "join_url": "",
             "url": f"{STORE}/p/natal-report", "asks": True, "note": "Ready in two days.", "updated_at": "2026-12-25T00:00:00.000Z",
             "description": f"## What's in it\n\n![A page]({STORE}/pic/{WRITTEN})\n\n<script>x</script>",
             "pictures": [picture(PIC, "A chart") | {"dark": picture(DARK)}],
             "sections": [
                 {"title": "Nutrition", "kind": "table", "content": {"columns": ["", "Per serve"], "rows": [["Energy", "<b>12</b>"]], "note": "1 serve"}},
                 {"title": "Terms", "kind": "text", "content": {"body": "No *returns*."}},
                 {"title": "Sample", "kind": "files", "content": {"files": [{"title": "Page one", "url": f"{STORE}/file/fil_1"}]}},
             ]},
            {"id": "prd_2", "slug": "tea", "name": "Tea", "summary": "", "category": "Tea", "label": "", "price": 1450,
             "price_text": "$14.50", "status": "sold_out", "join_url": "", "url": f"{STORE}/p/tea", "asks": False, "note": "",
             "updated_at": "2026-12-24T00:00:00.000Z", "description": "", "pictures": [], "sections": []},
            {"id": "prd_3", "slug": "circle", "name": "The Circle", "summary": "", "category": "", "label": "", "price": 0,
             "price_text": "$0", "status": "live", "join_url": "https://members.example.com/my/buy/circle", "url": f"{STORE}/p/circle",
             "asks": False, "personal": False, "note": "", "updated_at": "2026-12-24T00:00:00.000Z", "description": "", "pictures": [], "sections": []},
        ]  # fmt: skip

    def me(self, url: str, key: str) -> tuple[int, Any]:
        return (200, {"name": "Website", "account_id": "acc_1"}) if key == "good-key" else (401, None)

    def __call__(self, method: str, url: str, key: str, body: Any) -> tuple[int, bytes]:
        self.calls.append((method, url, body))
        if self.down:
            raise integrations.AppError("Couldn't reach Shop: connection refused")
        if "/pic/" in url:
            assert key == ""  # pictures are public: the key isn't sent
            return 200, WEBP
        if key != "good-key":
            return 403, b"{}"
        if url == f"{SHOP}/api/v1/catalogue":
            return 200, json.dumps({"data": self.products, "currency": "AUD", "store": STORE, "categories": ["Reports", "Tea"]}).encode()  # fmt: skip
        if url == f"{SHOP}/api/v1/sites" and method == "PUT":
            self.sites.append(body)
            return 200, json.dumps({"id": "sit_1", "secret": "shs_secret"}).encode()
        return 404, b"{}"


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeShop]:
    made = FakeShop()
    monkeypatch.setattr(shop, "call", made)
    monkeypatch.setattr(integrations, "fetch", made.me)
    monkeypatch.setattr(shop, "in_background", lambda work: work())
    yield made


def connect(client: TestClient, site_id: str, address: str = "https://stars.example") -> dict[str, Any]:
    if address:
        client.put(f"/api/v1/sites/{site_id}/publishing", json={"value": {"url": address}}).raise_for_status()
    r = client.put(f"/api/v1/sites/{site_id}/integrations/shop", json={"url": SHOP, "key": "good-key"})
    assert r.status_code == 200, r.text
    result: dict[str, Any] = r.json()
    return result


def publish(client: TestClient, site_id: str) -> dict[str, Any]:
    r = client.post(f"/api/v1/sites/{site_id}/publish", json={})
    assert r.status_code == 200, r.text
    result: dict[str, Any] = r.json()
    return result


def public(settings: Settings, site_id: str, path: str) -> str:
    return (site_folder(settings, site_id) / "public" / path).read_text()


def pages(client: TestClient, site_id: str) -> dict[str, dict[str, Any]]:
    return {p["slug"]: p for p in client.get(f"/api/v1/sites/{site_id}/pages").json()}


def test_something_personalised_is_filled_in_first(
    client: TestClient, site_id: str, settings: Settings, fake: FakeShop
) -> None:
    fake.products[0]["personal"] = True
    connect(client, site_id)
    publish(client, site_id)
    for path in ("shop/index.html", "shop/natal-report/index.html"):
        page = public(settings, site_id, path)
        assert 'data-ps-make="natal-report"' in page and "Personalise" in page and "_ps/shop.js" in page
        assert 'data-ps-add="natal-report"' not in page and "at the checkout" not in page


def test_connecting_makes_the_pages_and_publishing_makes_the_shop(
    client: TestClient, site_id: str, settings: Settings, fake: FakeShop
) -> None:
    said = connect(client, site_id)
    assert (
        said["check"]["ok"] and said["shop"]["products"] == 3 and said["shop"]["joined"] and not said["shop"]["problem"]
    )
    assert pages(client, site_id)["/shop"]["used_by"] == "Shop"
    publish(client, site_id)
    listed = public(settings, site_id, "shop/index.html")
    assert listed.index("Natal Report") < listed.index("Tea") < listed.index("The Circle")  # the shop's own order
    assert 'data-ps-add="natal-report"' in listed and 'data-ps-add="tea"' not in listed and "Sold out" in listed
    assert "https://members.example.com/my/buy/circle" in listed and 'data-ps-add="circle"' not in listed
    assert f'href="{STORE}/p/natal-report?site=https%3A%2F%2Fstars.example"' in listed  # without JavaScript
    page = public(settings, site_id, "shop/natal-report/index.html")
    assert "$79" in page and "Ready in two days." in page and "<h2>What" in page
    assert "<td>&lt;b&gt;12&lt;/b&gt;</td>" in page and "<em>returns</em>" in page and f"{STORE}/file/fil_1" in page
    assert "<script>x" not in page
    # Its pictures are the site's own, whole, with their smaller copies and the one for dark mode.
    assert f'src="../../media/shop/{PIC}/1200.webp"' in page and f"../../media/shop/{PIC}/320.webp 320w" in page
    assert f"../../media/shop/{DARK}/1200.webp" in page and 'alt="A chart"' in page
    assert f"../../media/shop/{WRITTEN}/written.webp" in page
    assert (site_folder(settings, site_id) / "public" / "media" / "shop" / PIC / "320.webp").is_file()
    # The cart, and nothing secret.
    assert re.search(rf'<script src="../../_ps/shop.js" data-store="{STORE}"></script>', page)
    assert (site_folder(settings, site_id) / "public" / "_ps" / "shop.js").is_file()
    everything = "".join(p.read_text(errors="ignore") for p in (site_folder(settings, site_id) / "public").rglob("*") if p.is_file())  # fmt: skip
    assert "good-key" not in everything and "shs_secret" not in everything
    assert "https://stars.example/shop/natal-report/" in public(settings, site_id, "sitemap.xml")


def test_shop_is_given_the_sites_look(client: TestClient, site_id: str, fake: FakeShop) -> None:
    connect(client, site_id)
    sent = fake.sites[-1]
    assert sent["url"] == "https://stars.example" and sent["hook_url"] == "https://stars.example/_ps/shop"
    look = sent["look"]
    assert look["home"] == "https://stars.example/shop/" and "--ps-accent" in look["css"]
    assert (
        "<header" in look["before"] and "<footer" in look["after"] and "<script" not in look["before"] + look["after"]
    )
    assert "ps-cart" in look["before"]
    for address in re.findall(r'(?:href|src)="([^"]*)"', look["before"] + look["after"]):
        assert address.startswith(("https://", "http://", "mailto:", "tel:", "data:")), address
    assert not re.search(r"url\((?!data:|https:|&quot;data:|\"data:|'data:|\"https:)", look["css"])


def test_a_site_with_no_address_yet(client: TestClient, site_id: str, settings: Settings, fake: FakeShop) -> None:
    said = connect(client, site_id, address="")
    assert said["check"]["ok"] and not said["shop"]["joined"] and fake.sites == []
    publish(client, site_id)
    assert f'href="{STORE}/p/natal-report"' in public(settings, site_id, "shop/index.html")


def signed(body: bytes, secret: str = "shs_secret", at: int | None = None) -> str:
    t = at or int(time.time())
    return f"t={t},v1={hmac.new(secret.encode(), f'{t}.'.encode() + body, hashlib.sha256).hexdigest()}"


def test_a_change_in_shop_is_published_without_anyones_unfinished_edits(
    client: TestClient, site_id: str, settings: Settings, fake: FakeShop
) -> None:
    connect(client, site_id)
    publish(client, site_id)
    home = pages(client, site_id)["/"]
    before = public(settings, site_id, "index.html")
    client.patch(f"/api/v1/sites/{site_id}/pages/{home['id']}", json={"title": "Half finished"}).raise_for_status()
    theme = client.get(f"/api/v1/sites/{site_id}/theme")
    with sites.site_db(settings, site_id) as conn:
        conn.execute("UPDATE site SET globals = json_set(globals, '$.nav', json('[]'))")  # the menu, half changed
    assert theme.status_code in (200, 404)
    fake.products[0] |= {"price": 8900, "price_text": "$89"}
    fake.products.pop()  # The Circle isn't sold any more
    app = client.app
    assert isinstance(getattr(app, "state", None), object)
    body = b'{"type": "product.changed"}'
    library = client.app.state.library  # type: ignore[attr-defined]
    assert shop.heard(settings, site_id, library, body, signed(body, "wrong")) == 403
    assert shop.heard(settings, site_id, library, body, signed(body, at=int(time.time()) - 9999)) == 403
    assert "$79" in public(settings, site_id, "shop/index.html")
    assert shop.heard(settings, site_id, library, body, signed(body)) == 202
    listed = public(settings, site_id, "shop/index.html")
    assert "$89" in listed and "The Circle" not in listed
    assert not (site_folder(settings, site_id) / "public" / "shop" / "circle").exists()
    assert public(settings, site_id, "index.html") == before
    # The edits are still there, for when they're ready.
    assert pages(client, site_id)["/"]["title"] == "Half finished"


def test_the_message_arrives_at_the_sites_own_address(client: TestClient, site_id: str, settings: Settings, fake: FakeShop) -> None:  # fmt: skip
    connect(client, site_id)
    publish(client, site_id)
    fake.products[0]["price_text"] = "$99"
    here = PublishedSites(client.app, settings, client.app.state.library)  # type: ignore[attr-defined]
    here.lookup = lambda host: (str(settings.data_dir), site_id) if host == "stars.example" else None  # type: ignore[assignment]
    visitor = TestClient(here, base_url="https://stars.example")
    body = b'{"type": "product.changed"}'
    assert visitor.get("/_ps/shop").status_code == 404
    assert visitor.post("/_ps/shop", content=body).status_code == 403
    assert visitor.post("/_ps/shop", content=body, headers={"X-Studio-Signature": signed(body)}).status_code == 202
    assert "$99" in public(settings, site_id, "shop/index.html")


def test_the_site_works_when_shop_doesnt(client: TestClient, site_id: str, settings: Settings, fake: FakeShop) -> None:
    connect(client, site_id)
    fake.down = True
    report = publish(client, site_id)
    assert any("as they were last time" in w for w in report["warnings"])
    assert "Natal Report" in public(settings, site_id, "shop/index.html")
    shop.refresh_due(settings, client.app.state.library)  # type: ignore[attr-defined]


def test_the_hourly_look(client: TestClient, site_id: str, settings: Settings, fake: FakeShop) -> None:
    connect(client, site_id)
    publish(client, site_id)
    fake.products[0]["price_text"] = "$95"
    library = client.app.state.library  # type: ignore[attr-defined]
    shop.refresh_due(settings, library)
    assert "$79" in public(settings, site_id, "shop/index.html")  # asked not long ago
    kept = site_folder(settings, site_id) / "shop.json"
    kept.write_text(json.dumps(json.loads(kept.read_text()) | {"at": "2026-01-01T00:00:00.000Z"}))
    shop.refresh_due(settings, library)
    assert "$95" in public(settings, site_id, "shop/index.html")


def test_choosing_products_and_the_cart(client: TestClient, site_id: str, settings: Settings, fake: FakeShop) -> None:
    connect(client, site_id)
    data = client.get(f"/api/v1/sites/{site_id}/shop").json()
    assert [p["name"] for p in data["list"]] == ["Natal Report", "Tea", "The Circle"] and data["cart"] is True
    index = pages(client, site_id)["/shop"]
    base = f"/api/v1/sites/{site_id}/pages/{index['id']}/sections"
    for body in (
        {"component": "core/shop-featured", "values": {"products": ["prd_2"], "showPrice": True}},
        {
            "component": "core/shop-products",
            "values": {"heading": "Two", "products": ["prd_3", "prd_1"]},
            "variant": "lead",
        },
        {"component": "core/shop-products", "values": {"heading": "Only tea", "category": "tea"}, "variant": "list"},
    ):
        r = client.post(base, json=body)
        assert r.status_code == 201, r.text
    publish(client, site_id)
    page = public(settings, site_id, "shop/index.html")
    two = page.split(">Two</h2>")[1].split("</section>")[0]
    assert two.index("The Circle") < two.index("Natal Report") and "Tea" not in two
    assert "Natal Report" not in page.split(">Only tea</h2>")[1].split("</section>")[0]
    assert "data-ps-cart" in page
    assert client.put(f"/api/v1/sites/{site_id}/shop", json={"cart": False}).json()["cart"] is False
    publish(client, site_id)
    assert "data-ps-cart" not in public(settings, site_id, "shop/index.html")


def test_without_shop_its_sections_arent_offered(
    client: TestClient, site_id: str, settings: Settings, fake: FakeShop
) -> None:
    def offered() -> dict[str, bool]:
        return {c["id"]: c["available"] for c in client.get(f"/api/v1/sites/{site_id}/components").json()}

    assert offered()["core/shop-products"] is False
    connect(client, site_id)
    assert offered()["core/shop-products"] is True
    client.put(f"/api/v1/sites/{site_id}/integrations/shop", json={"url": ""}).raise_for_status()
    publish(client, site_id)
    assert "Natal Report" not in public(settings, site_id, "shop/index.html")
    assert not (site_folder(settings, site_id) / "published.db").exists()
    # Connected again, the same pages are used.
    connect(client, site_id)
    assert sum(1 for slug in pages(client, site_id) if slug.startswith("/shop")) == 2


def test_long_menus_are_one_button_on_a_phone(client: TestClient, site_id: str, settings: Settings) -> None:
    publish(client, site_id)
    page = Path(site_folder(settings, site_id) / "public" / "index.html").read_text()
    links = page.split('<nav class="nav__links"')[1].split("</nav>")[0]
    assert ('class="ps-burger"' in links) == (links.count('class="nav__link') > 3)
