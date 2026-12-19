"""0.9: the real starter templates, templates that carry collections and site values, and the
Command and Plans sections."""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from studioapps.pages.app import create_app
from studioapps.pages.config import Settings

REAL = Path(__file__).resolve().parents[2] / "starter-templates"
PRODUCT = "org.studioapps.templates.product-site"


@pytest.fixture
def real(tmp_path: Path, settings: Settings) -> Iterator[TestClient]:
    """An install with the starters as they ship."""
    from conftest import OWNER

    cfg = Settings(data_dir=tmp_path / "real", web_dir=settings.web_dir, starters_dir=REAL)
    with TestClient(create_app(cfg)) as c:
        r = c.post("/api/v1/auth/setup", json=OWNER)
        c.headers["X-CSRF-Token"] = r.json()["csrf"]
        yield c


def _site(c: TestClient) -> str:
    return str(c.get("/api/v1/sites").json()[0]["id"])


def _page(c: TestClient, site: str, slug: str) -> str:
    pages = c.get(f"/api/v1/sites/{site}/pages").json()
    page = next(p for p in pages if p["slug"] == slug)
    return c.get(f"/api/v1/sites/{site}/preview/{page['id']}").text


def test_the_product_site_starter(real: TestClient) -> None:
    site = _site(real)
    slugs = {p["slug"] for p in real.get(f"/api/v1/sites/{site}/pages").json()}
    assert {"/", "/features", "/get-started", "/self-host", "/guides", "/blog", "/releases", "/about", "/contact",
            "/privacy", "/terms", "/blog/item-template"} <= slugs  # fmt: skip
    collections = {c["id"]: c for c in real.get(f"/api/v1/sites/{site}/collections").json()}
    assert set(collections) == {"guides", "blog", "releases"}
    assert collections["blog"]["feed"] is True and collections["guides"]["sort"] == "title"
    values = real.get(f"/api/v1/sites/{site}/globals").json()
    assert [f["key"] for f in values["schema"]][:2] == ["appUrl", "signupPath"]
    assert values["globals"]["installerCommand"].startswith("curl -fsSL")

    home = _page(real, site, "/")
    # Site values in links and in the menu become the addresses they stand for.
    assert 'href="https://app.lumen.example/signup"' in home and 'href="https://app.lumen.example/login"' in home
    assert "{{" not in home and "Free. Hosted with up to 200 projects" in home
    assert 'class="plans__card plans__card--featured"' in home

    selfhost = _page(real, site, "/self-host")
    assert "<code>curl -fsSL https://lumen.example/install | sudo bash</code>" in selfhost
    assert 'data-ps-copy="Copy" hidden>Copy</button>' in selfhost
    # The preview's policy runs no scripts, so there the command is simply there to select.
    pages = real.get(f"/api/v1/sites/{site}/pages").json()
    page_id = next(p["id"] for p in pages if p["slug"] == "/self-host")
    csp = real.get(f"/api/v1/sites/{site}/preview/{page_id}").headers["content-security-policy"]
    assert "default-src 'none'" in csp and "script-src 'self';" in csp


def test_publishing_the_product_site(real: TestClient, tmp_path: Path) -> None:
    site = _site(real)
    report = real.post(f"/api/v1/sites/{site}/publish").json()
    assert report["pages"] == 11  # item pages aren't pages of their own
    out = tmp_path / "real" / "sites" / site / "public"
    selfhost = (out / "self-host" / "index.html").read_text()
    assert "navigator.clipboard" in selfhost and "data-ps-copy" in selfhost
    assert "navigator.clipboard" not in (out / "index.html").read_text()  # only where there's a Command section
    assert not (out / "blog" / "feed.xml").exists()  # feeds need the site's address (Settings → Publishing)
    # The Contact page publishes without a Forms connected: the form section shows nothing.
    contact = (out / "contact" / "index.html").read_text()
    assert "<iframe" not in contact and "Choose a Forms form" not in contact


def test_quiet_installs_too(real: TestClient) -> None:
    templates = {t["id"]: t for t in real.get("/api/v1/templates").json()}
    assert {PRODUCT, "org.studioapps.templates.quiet"} <= set(templates)
    assert templates[PRODUCT]["version"] == "0.3.0"


def test_export_carries_collections_and_site_values(real: TestClient) -> None:
    site = _site(real)
    api = f"/api/v1/sites/{site}"
    item = real.post(f"{api}/collections/blog/items", json={"values": {"title": "Hello", "body": "First post."}}).json()
    real.patch(f"{api}/items/{item['id']}", json={"status": "published", "published_at": "2026-11-01"})
    body = {"name": "Mine", "id": "com.example.templates.mine", "version": "1.0.0"}
    r = real.post(f"{api}/export", json=body)
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        data = json.loads(zf.read("template.json"))
    blog = next(c for c in data["collections"] if c["id"] == "blog")
    assert blog["items"][0]["slug"] == "hello" and blog["items"][0]["status"] == "published"
    assert next(p for p in data["pages"] if p["id"] == blog["itemPage"])["template"] is True
    assert data["globals"]["installerCommand"].startswith("curl") and data["globalsSchema"]

    # Install it and make a new site from it: everything comes back.
    up = real.post("/api/v1/templates/upload", files={"file": ("mine.zip", r.content, "application/zip")})
    assert up.status_code == 201, up.text
    new = real.post("/api/v1/sites", json={"template": "com.example.templates.mine", "name": "Copy"}).json()
    cols = {c["id"] for c in real.get(f"/api/v1/sites/{new['id']}/collections").json()}
    assert cols == {"guides", "blog", "releases"}
    posts = real.get(f"/api/v1/sites/{new['id']}/collections/blog/items").json()
    assert [p["slug"] for p in posts] == ["hello"]
    assert real.get(f"/api/v1/sites/{new['id']}/globals").json()["schema"]
    page = real.get(f"/site/{new['id']}/blog/hello").text
    assert "First post." in page


def _zip(data: dict[str, Any]) -> bytes:
    shot = (REAL / "product-site" / "screenshot.webp").read_bytes()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("template.json", json.dumps(data))
        zf.writestr("screenshot.webp", shot)
    return buf.getvalue()


def test_bad_collections_are_left_out(real: TestClient) -> None:
    base = json.loads((REAL / "product-site" / "template.json").read_text())
    base |= {"id": "com.example.templates.bad", "theme": {}}
    for p in base["pages"]:
        for s in p["sections"]:
            s["values"] = {k: v for k, v in s["values"].items() if not str(v).startswith("assets/")}
    cols = base["collections"]
    cols[0] = cols[0] | {"path": "/elsewhere"}  # not its index page's address
    cols[1] = cols[1] | {"fields": [{"key": "body", "type": "markdown"}]}  # no title field
    cols[2] = cols[2] | {"items": [{"slug": "../x", "values": {}}, {"slug": "ok", "values": {"title": "Ok"}, "status": "published",
                                                               "published_at": "not a date"}]}  # fmt: skip
    r = real.post("/api/v1/templates/upload", files={"file": ("bad.zip", _zip(base), "application/zip")})
    assert r.status_code == 201, r.text
    warnings = " ".join(r.json()["report"]["warnings"])
    assert "Guides was left out" in warnings and "Blog was left out" in warnings and "'../x' was left out" in warnings
    new = real.post("/api/v1/sites", json={"template": "com.example.templates.bad"}).json()
    items = real.get(f"/api/v1/sites/{new['id']}/collections/releases/items").json()
    assert [(i["slug"], i["published_at"]) for i in items] == [("ok", None)]


@pytest.mark.parametrize(
    ("template", "brand", "slugs"),
    [
        ("org.studioapps.templates.service-business", "studio-ink", {"/", "/services", "/about", "/contact"}),
        ("org.studioapps.templates.consultant", "studio-stone", {"/", "/work-with-me", "/about", "/contact"}),
    ],
)
def test_the_studio_starters(real: TestClient, tmp_path: Path, template: str, brand: str, slugs: set[str]) -> None:
    from studioapps.pages.render.brand import PRESETS

    templates = {t["id"]: t for t in real.get("/api/v1/templates").json()}
    assert template in templates
    site = real.post("/api/v1/sites", json={"template": template}).json()["id"]
    assert {p["slug"] for p in real.get(f"/api/v1/sites/{site}/pages").json()} == slugs
    # On its Studio brand, with that brand's fonts in the site, never fetched from a font service.
    theme = real.get(f"/api/v1/sites/{site}/theme").json()["theme"]
    preset = next(p for p in PRESETS if p["id"] == brand)
    assert theme["style"] == preset["style"] and theme["fonts"] == preset["fonts"]
    assert {f["family"] for f in theme["fontFiles"]} == set(preset["fonts"].values())
    home = _page(real, site, "/")
    assert "{{" not in home and "fonts.googleapis" not in home
    report = real.post(f"/api/v1/sites/{site}/publish").json()
    assert report["pages"] == len(slugs)
    out = tmp_path / "real" / "sites" / site / "public"
    assert (out / "assets" / "fonts" / "inter-latin-wght-normal.woff2").is_file()
    page = (out / "index.html").read_text()
    assert 'data-ps-motion="' in page and "ps-c-core-testimonials" in page


SHARP = "org.studioapps.templates.sharp"


def test_the_sharp_starter(real: TestClient) -> None:
    detail = real.get(f"/api/v1/templates/{SHARP}").json()
    assert detail["name"] == "Sharp"
    site = real.post("/api/v1/sites", json={"template": SHARP, "name": "Sharp test"}).json()["id"]
    slugs = {p["slug"] for p in real.get(f"/api/v1/sites/{site}/pages").json()}
    assert {"/", "/features", "/pricing", "/contact"} <= slugs
    home = _page(real, site, "/")
    assert "{{" not in home and "sh__lead" in home and "Wicked" in home
    assert "assets/mark.svg" in home and "social-tiktok.svg" in home
